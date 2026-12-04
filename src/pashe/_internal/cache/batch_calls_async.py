from __future__ import annotations

import dataclasses
import functools
from typing import TYPE_CHECKING, NamedTuple, final

from pashe._internal.cache.answer import Answer, Miss, StaleWindow
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe._internal.cache.loads_async import AsyncLoadLimit
from pashe._internal.cache.loads_base import Stopwatch, WhenFull
from pashe._internal.keys.layout import KeyPrefix
from pashe.errors import BackendError, LoadLimitError
from pashe.hooks import CacheStatus, ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping, Sequence

    from pashe._internal.cache.answer import CachedResult, CallReporter
    from pashe._internal.cache.background_refresh_async import AsyncBackgroundRefresh
    from pashe._internal.cache.call_results_async import AsyncCallResults
    from pashe._internal.cache.local_writes_async import AsyncLocalWrites
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.entry_key import EntryKey
    from pashe._internal.locks.leases_async import AsyncLease, AsyncLeases
    from pashe.hooks import Hook

type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]

type _Answers[K: Hashable, R] = dict[K, Answer[R]]
type _Cached[K: Hashable, R] = dict[K, CachedResult[R]]


@final
class AsyncBatchCalls[K: Hashable, R]:
    # The calls of one batch function: reads every item at once, loads the missing ones in one call.
    __slots__ = (
        "_background_refresh",
        "_call_results",
        "_clock",
        "_hooks",
        "_leases",
        "_load_limit",
        "_local_writes",
        "_policy",
        "_reporter",
    )

    def __init__(
        self,
        policy: Policy,
        *,
        call_results: AsyncCallResults[R],
        local_writes: AsyncLocalWrites,
        leases: AsyncLeases,
        background_refresh: AsyncBackgroundRefresh[R],
        reporter: CallReporter,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._policy = policy
        self._call_results = call_results
        self._local_writes = local_writes
        self._leases = leases
        self._background_refresh = background_refresh
        self._reporter = reporter
        self._hooks = hooks
        self._clock = clock

        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load(self, entry_keys: Mapping[K, EntryKey], load: AsyncBatchFunction[K, R]) -> dict[K, R]:
        local_writes = self._local_writes
        remembers = local_writes.remembers
        states = {item: local_writes.stamp(entry_key.key) for item, entry_key in entry_keys.items() if remembers}

        answers = await self._answer(entry_keys, load)
        for answered in answers.keys() & states.keys():
            local_writes.remember(entry_keys[answered], answers[answered], state=states[answered])

        return {item: answers[item].result for item in entry_keys if item in answers}

    async def refresh(self, entry_keys: Mapping[K, EntryKey], load: AsyncBatchFunction[K, R]) -> dict[K, R]:
        """Load every item whatever is stored; the stored result of one the load leaves out is deleted."""
        if not entry_keys:
            return {}

        every = await self._call_results.get_many_stored(list(entry_keys.values()))
        stopwatch = Stopwatch()
        load_every = functools.partial(load, list(entry_keys))
        loaded = await self._load_limit.run(load_every, stopwatch, key="", when_full=WhenFull.WAIT)

        cached = dict(zip(entry_keys, every, strict=True))
        await self._call_results.set_many_refreshed(
            [(one, loaded[item]) for item, one in cached.items() if item in loaded],
            [one for item, one in cached.items() if item not in loaded],
            load_seconds=stopwatch.seconds,
        )

        return {item: loaded[item] for item in entry_keys if item in loaded}

    async def _answer(self, entry_keys: Mapping[K, EntryKey], load: AsyncBatchFunction[K, R]) -> _Answers[K, R]:
        """The answers of the items that have one, reported: cached, or loaded in one call."""
        answers, missing, due = await self._split(entry_keys)
        for answered in answers:
            self._reporter.report(entry_keys[answered], answers[answered])
        if due:
            await self._refresh_in_background(due, load)

        if not missing:
            return answers

        stopwatch = Stopwatch()
        loaded = await self._load_missing(missing, load, stopwatch)
        for missed in missing:
            self._reporter.report(entry_keys[missed], loaded.get(missed, Miss(load_seconds=stopwatch.seconds)))

        return answers | loaded

    async def _split(  # noqa: WPS210, WPS231 - one read of every item, and what each answer is
        self,
        entry_keys: Mapping[K, EntryKey],
    ) -> _Split[K, R]:
        """The answers of the items that have one, what the others have instead, and the items due for a refresh.

        An answer is due by Stale.while_revalidate or Stampede.refresh_early; the others have a stale result or none.
        """
        answers: dict[K, Answer[R]] = {}
        if self._local_writes.remembers:
            for item, entry_key in entry_keys.items():
                remembered = self._local_writes.get_remembered(entry_key)
                if isinstance(remembered, Answer):
                    answers[item] = remembered

        asked = {unknown: entry_keys[unknown] for unknown in entry_keys if unknown not in answers}
        if not asked:
            return _Split(answers, {}, {})

        missing: dict[K, CachedResult[R]] = {}
        due: dict[K, CachedResult[R]] = {}
        # inside no_cache nothing stored answers: every item loads, and what it loads is stored
        if in_no_cache():
            every = await self._call_results.get_many_stored(list(asked.values()))
        else:
            every = await self._call_results.get_many(list(asked.values()), on_error=OnError.IGNORE)

        for asked_item, cached in zip(asked, every, strict=True):
            if isinstance(cached.answer, Answer):
                answers[asked_item] = cached.answer
                if self._policy.should_refresh(cached.answer):
                    due[asked_item] = cached
            else:
                missing[asked_item] = cached

        return _Split(answers, missing, due)

    async def _refresh_in_background(self, due: Mapping[K, CachedResult[R]], load: AsyncBatchFunction[K, R]) -> None:
        """One load in the background of the due items no other call refreshes already."""
        items = list(due)

        async def refresh(positions: Sequence[int]) -> _Answers[K, R]:  # noqa: WPS430 - over the due items of this call
            held = {items[position]: due[items[position]] for position in positions}
            return await self._load_and_set(held, load, Stopwatch(), when_full=WhenFull.REFUSE)

        await self._background_refresh.start_many([cached.stored.entry_key.key for cached in due.values()], refresh)

    async def _load_missing(
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
    ) -> _Answers[K, R]:
        """Load the missing items in one call, or answer with their stale results as Stale lets them."""
        if_slow = self._policy.stale.if_slow
        every_slow_stale = all(
            cached.stale is not None and StaleWindow.IF_SLOW in cached.stale.windows for cached in missing.values()
        )
        if if_slow is not None and every_slow_stale:
            return await self._serve_stale_or_load(missing, load, stopwatch, slow_after=if_slow.after)

        if self._policy.stampede.lock_ttl > 0 and any(cached.stale is None for cached in missing.values()):
            return await self._load_under_locks(missing, load, stopwatch)

        return await self._load_or_serve_stale_if_error(missing, load, stopwatch)

    async def _serve_stale_or_load(  # noqa: WPS210, WPS231 - one load, and each way a stale result answers for it
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
        *,
        slow_after: float,
    ) -> _Answers[K, R]:
        """Every item has a stale result in Stale.if_slow: the load runs in the background.

        The stale results answer what it has not loaded after slow_after, or what another call refreshes already.
        """
        items = list(missing)
        loading: set[K] = set()

        async def load_held(positions: Sequence[int]) -> _Answers[K, R]:  # noqa: WPS430 - over the items of this call
            held = {items[position]: missing[items[position]] for position in positions}
            loading.update(held)
            return await self._load_and_set(held, load, stopwatch, when_full=WhenFull.REFUSE)

        keys = [cached.stored.entry_key.key for cached in missing.values()]
        try:
            loaded = await self._background_refresh.start_many_and_wait(keys, load_held, slow_after=slow_after)
        except LoadLimitError as error:
            # the load refused at a full limit, as the stale results answer what it refused
            self._hooks.on_error(ErrorEvent(Operation.LOAD, "", error))
            now = self._clock()
            return {
                item: cached.stale.refused_answer(answered_at=now, load_seconds=stopwatch.seconds)
                for item, cached in missing.items()
                if cached.stale is not None
            }
        except Exception as error:
            stale = self._stale_answers(missing, error, load_seconds=stopwatch.seconds)
            if stale is None:
                raise
            self._hooks.on_error(ErrorEvent(Operation.LOAD, "", error))
            return stale

        # an item the finished load left out has no answer; a stale result answers one it has not loaded yet
        answered_by_load: set[K] = set() if loaded is None else loading
        now = self._clock()
        answers: dict[K, Answer[R]] = dict(loaded or {})
        for item, cached in missing.items():
            if item not in answered_by_load and cached.stale is not None:
                answers[item] = cached.stale.answer(
                    CacheStatus.STALE_IF_SLOW, answered_at=now, load_seconds=stopwatch.seconds
                )
        return answers

    async def _load_under_locks(  # noqa: WPS210, WPS231 - the locks, the read after the wait and the load in one body
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
    ) -> _Answers[K, R]:
        """One load across processes of each item with no stale result: one another process loaded meanwhile is read.

        The locks are taken in the order of their keys, so two batches that wait for each other's never hold one each.
        Without the locks, as the backend fails, the batch loads on its own.
        """
        cold = {item: cached for item, cached in missing.items() if cached.stale is None}
        order = sorted(cold, key=lambda item: cold[item].stored.entry_key.key)
        leases = await self._lock_loads([cold[item].stored.entry_key.key for item in order])
        if leases is None:
            return await self._load_or_serve_stale_if_error(missing, load, stopwatch)

        try:  # noqa: WPS229 - the locks go back whatever the read after the wait and the load do
            # what the loads this batch waited for left; a backend that fails now leaves them as they were
            waited = [cold[item] for item in order]
            try:  # noqa: WPS505 - the read after the wait, inside the hold of the locks
                stored = await self._call_results.get_many(
                    [cached.stored.entry_key for cached in waited], on_error=OnError.RAISE
                )
            except BackendError as error:
                self._hooks.on_error(ErrorEvent(Operation.GET, "", error))
                stored = waited

            again = dict(zip(order, stored, strict=True))
            hits = {
                item: dataclasses.replace(cached.answer, status=CacheStatus.HIT)
                for item, cached in again.items()
                if isinstance(cached.answer, Answer)
            }
            still = {item: again.get(item, cached) for item, cached in missing.items() if item not in hits}

            if not still:
                return hits
            return hits | await self._load_or_serve_stale_if_error(still, load, stopwatch)
        finally:
            for lease in leases:
                await lease.release()  # noqa: WPS476 - each lock its own call

    async def _lock_loads(self, keys: Sequence[str]) -> list[AsyncLease] | None:
        """The load lock of each key, waiting while another load holds it; None if the backend failed.

        The locks it took before the backend failed go back first.
        """
        leases: list[AsyncLease] = []
        try:
            for key in keys:
                # with no timeout, a lease always comes
                lease = await self._leases.acquire(  # noqa: WPS476 - in order, one after another
                    (KeyPrefix.LOAD_LOCK + key,), self._policy.stampede.lock_ttl, key=key
                )
                if lease is not None:
                    leases.append(lease)
        except BackendError as error:
            self._hooks.on_error(ErrorEvent(Operation.LOAD_LOCK, "", error))
            for taken in leases:
                await taken.release()  # noqa: WPS476 - each lock its own call
            return None
        return leases

    async def _load_or_serve_stale_if_error(
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
    ) -> _Answers[K, R]:
        """Load the missing items in one call and set what it returned; if it fails, their stale results answer."""
        try:
            return await self._load_and_set(missing, load, stopwatch, when_full=WhenFull.WAIT)
        except Exception as error:
            stale = self._stale_answers(missing, error, load_seconds=stopwatch.seconds)
            if stale is None:
                raise
            self._hooks.on_error(ErrorEvent(Operation.LOAD, "", error))
            return stale

    async def _load_and_set(
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
        *,
        when_full: WhenFull,
    ) -> _Answers[K, R]:
        """Load the items in one call and set what it returned; an item it left out has no answer."""
        load_missing = functools.partial(load, list(missing))
        loaded = await self._load_limit.run(load_missing, stopwatch, key="", when_full=when_full)

        returned = [item for item in missing if item in loaded]
        answers = await self._call_results.set_many_loaded(
            [(missing[item], loaded[item]) for item in returned], load_seconds=stopwatch.seconds
        )
        return dict(zip(returned, answers, strict=True))

    def _stale_answers(
        self,
        missing: Mapping[K, CachedResult[R]],
        error: Exception,
        *,
        load_seconds: float,
    ) -> dict[K, Answer[R]] | None:
        """What answers after the load failed; None unless every item has a stale result in Stale.if_error.

        The items are one call, so with one of them missing the error goes to the caller.
        """
        now = self._clock()
        answers: dict[K, Answer[R]] = {}
        for item, cached in missing.items():
            if cached.stale is None:
                return None
            answer = self._policy.stale_answer(cached.stale, error, now, load_seconds=load_seconds)
            if answer is None:
                return None
            answers[item] = answer
        return answers


@final
class _Split[K: Hashable, R](NamedTuple):
    # the items of a call by what the cache has for them
    answers: _Answers[K, R]  # an answer each, fresh or stale while it refreshes
    missing: _Cached[K, R]  # none to answer with: a stale result or nothing
    due: _Cached[K, R]  # answered, and to refresh in the background
