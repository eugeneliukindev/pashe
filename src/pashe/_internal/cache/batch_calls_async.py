from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Answer, Miss
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe._internal.cache.loads_async import AsyncLoadLimit
from pashe._internal.cache.loads_base import Stopwatch, WhenFull
from pashe.errors import InvalidOptionsError
from pashe.hooks import ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping

    from pashe._internal.cache.answer import CachedResult, CallReporter
    from pashe._internal.cache.call_results_async import AsyncCallResults
    from pashe._internal.cache.local_writes_async import AsyncLocalWrites
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.entry_key import EntryKey
    from pashe.hooks import Hook

type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]

type _Answers[K: Hashable, R] = dict[K, Answer[R]]
type _Cached[K: Hashable, R] = dict[K, CachedResult[R]]


def avalidate_batch_policy(policy: Policy) -> None:
    """InvalidOptionsError for an option a batch cannot serve.

    A batch shares no loads, waits for its load and refreshes nothing in the background.
    """
    refused = [
        name
        for name, given in (
            ("Stampede.lock_ttl", policy.stampede.lock_ttl),
            ("Stampede.refresh_early", policy.stampede.refresh_early),
            ("Stale.while_revalidate", policy.stale.while_revalidate),
            ("Stale.if_slow", policy.stale.if_slow),
        )
        if given
    ]

    if refused:
        names = ", ".join(refused)
        msg = (
            f"a batch shares no loads, waits for its load and refreshes nothing in the background: it takes no {names}"
        )
        raise InvalidOptionsError(msg)


@final
class AsyncBatchCalls[K: Hashable, R]:
    # The calls of one batch function: reads every item at once, loads the missing ones in one call.
    __slots__ = ("_call_results", "_clock", "_hooks", "_load_limit", "_local_writes", "_policy", "_reporter")

    def __init__(
        self,
        policy: Policy,
        *,
        call_results: AsyncCallResults[R],
        local_writes: AsyncLocalWrites,
        reporter: CallReporter,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._policy = policy
        self._call_results = call_results
        self._local_writes = local_writes
        self._reporter = reporter
        self._hooks = hooks
        self._clock = clock

        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load(self, entry_keys: Mapping[K, EntryKey], load: AsyncBatchFunction[K, R]) -> dict[K, R]:
        local_writes = self._local_writes
        remembers = local_writes.remembers
        states = {item: local_writes.get_stamp(entry_key.key) for item, entry_key in entry_keys.items() if remembers}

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
        answers, missing = await self._split_answered(entry_keys)
        for answered in answers:
            self._reporter.report(entry_keys[answered], answers[answered])

        if not missing:
            return answers

        stopwatch = Stopwatch()
        loaded = await self._load_and_set(missing, load, stopwatch)
        for missed in missing:
            self._reporter.report(entry_keys[missed], loaded.get(missed, Miss(load_seconds=stopwatch.seconds)))

        return answers | loaded

    async def _split_answered(self, entry_keys: Mapping[K, EntryKey]) -> tuple[_Answers[K, R], _Cached[K, R]]:
        """The answers of the items that have one, and what the others have instead, such as a stale result."""
        answers: dict[K, Answer[R]] = {}
        if self._local_writes.remembers:
            for item, entry_key in entry_keys.items():
                remembered = self._local_writes.get_remembered(entry_key)
                if isinstance(remembered, Answer):
                    answers[item] = remembered

        asked = {unknown: entry_keys[unknown] for unknown in entry_keys if unknown not in answers}
        if not asked:
            return answers, {}

        missing: dict[K, CachedResult[R]] = {}
        # inside no_cache nothing stored answers: every item loads, and what it loads is stored
        if in_no_cache():
            every = await self._call_results.get_many_stored(list(asked.values()))
        else:
            every = await self._call_results.get_many(list(asked.values()), on_error=OnError.IGNORE)

        for asked_item, cached in zip(asked, every, strict=True):
            if isinstance(cached.answer, Answer):
                answers[asked_item] = cached.answer
            else:
                missing[asked_item] = cached

        return answers, missing

    async def _load_and_set(
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
    ) -> dict[K, Answer[R]]:
        """Load the missing items in one call and set what it returned; an item it left out has no answer."""
        load_missing = functools.partial(load, list(missing))
        try:
            loaded = await self._load_limit.run(load_missing, stopwatch, key="", when_full=WhenFull.WAIT)
        except Exception as error:
            stale = self._stale_answers(missing, error, load_seconds=stopwatch.seconds)
            if stale is None:
                raise
            self._hooks.on_error(ErrorEvent(Operation.LOAD, "", error))
            return stale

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
