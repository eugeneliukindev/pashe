from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import (
    Answer,
    CachedResult,
    CallReporter,
    Miss,
    NotFoundAnswer,
    StaleResult,
    StaleWindow,
    result_of,
)
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe._internal.cache.loads_async import AsyncLoadLimit, AsyncSharedLoads
from pashe._internal.cache.loads_base import Stopwatch, WhenFull
from pashe._internal.keys.layout import KeyPrefix
from pashe.errors import BackendError, LoadLimitError, NotFoundError
from pashe.hooks import CacheStatus, ErrorEvent, Hook, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.cache.background_refresh_async import AsyncBackgroundRefresh
    from pashe._internal.cache.call_results_async import AsyncCallResults
    from pashe._internal.cache.local_writes_async import AsyncLocalWrites
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.entry_key import EntryKey
    from pashe._internal.locks.leases_async import AsyncLeases

type AsyncLoad[R] = Callable[[], Awaitable[R]]


@final
class AsyncFunctionCalls[R]:
    # The calls of one function: the order of what a call does. It answers from what is cached, or loads
    # and sets. Its policy decides, and the hooks hear of what it works around.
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
        "_shared_loads",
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

        self._shared_loads = AsyncSharedLoads()
        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load(self, entry_key: EntryKey, load: AsyncLoad[R]) -> R:
        """A cancelled call is not reported: nobody waits for its answer."""
        call = _Call(entry_key=entry_key, load=load)
        try:
            answer = await self._answer(call)
        except Exception as error:
            try:  # noqa: WPS505 - the error of a hook must not replace that of the call
                self._reporter.report(entry_key, Miss(load_seconds=call.load_seconds))
            except Exception as hook_error:  # noqa: BLE001 - not dropped: told on the error of the call, which goes up
                error.add_note(f"a hook raised on reporting it: {hook_error!r}")
            raise
        self._reporter.report(entry_key, answer)
        return result_of(answer)

    async def refresh(self, entry_key: EntryKey, load: AsyncLoad[R]) -> R:
        cached = await self._call_results.get_stored(entry_key)
        stopwatch = Stopwatch()
        result = await self._load_limit.run(load, stopwatch, key=entry_key.stored_key, when_full=WhenFull.WAIT)
        await self._call_results.set_refreshed(cached, result, load_seconds=stopwatch.seconds)
        return result

    async def _answer(self, call: _Call[R]) -> Answer[R] | NotFoundAnswer:
        entry_key = call.entry_key
        if in_no_cache():
            return await self._load_and_set(call, await self._call_results.get_stored(entry_key))

        local_writes = self._local_writes
        remembers = local_writes.remembers
        remembered = local_writes.get_remembered(entry_key) if remembers else None
        if remembered is not None:
            return remembered

        state = local_writes.get_stamp(entry_key.key)
        if self._policy.stampede.share_loads:
            # a load that started before a write by hand or an invalidation is shared with no call after it
            answer = await self._shared_loads.share((entry_key.key, state), self._cached_or_loaded, call)
        else:
            answer = await self._cached_or_loaded(call)
        if remembers:
            local_writes.remember(entry_key, answer, state=state)
        return answer

    async def _load_and_set(
        self,
        call: _Call[R],
        cached: CachedResult[R],
        *,
        when_full: WhenFull = WhenFull.WAIT,
    ) -> Answer[R]:
        key = call.entry_key.stored_key
        stopwatch = Stopwatch()
        try:
            result = await self._load_limit.run(call.load, stopwatch, key=key, when_full=when_full)
        except Exception as error:
            if not self._policy.is_not_found(error):
                raise
            await self._call_results.set_not_found(cached)
            raise NotFoundError(key) from error
        finally:
            call.load_seconds = stopwatch.seconds
        return await self._call_results.set_loaded(cached, result, load_seconds=stopwatch.seconds)

    async def _cached_or_loaded(self, call: _Call[R]) -> Answer[R] | NotFoundAnswer:
        cached = await self._call_results.get(call.entry_key, on_error=OnError.IGNORE)
        answer = cached.answer
        if answer is not None:
            if isinstance(answer, Answer) and self._policy.should_refresh(answer):
                await self._refresh_in_background(call, cached)
            return answer

        if cached.stale is not None:
            return await self._serve_stale_or_load(call, cached, cached.stale)
        if self._policy.stampede.lock_ttl > 0:
            return await self._load_under_lock(call, cached)
        return await self._load_and_set(call, cached)

    async def _refresh_in_background(self, call: _Call[R], cached: CachedResult[R]) -> None:
        # apart from _cached_or_loaded, where what the lambda closes over would cost every hit
        await self._background_refresh.start(
            call.entry_key.key, lambda: self._load_and_set(call, cached, when_full=WhenFull.REFUSE)
        )

    async def _serve_stale_or_load(  # noqa: WPS231 - one stale result, and each way it answers in place of the load
        self,
        call: _Call[R],
        cached: CachedResult[R],
        stale: StaleResult[R],
    ) -> Answer[R]:
        """A result past its TTL that a window of Stale keeps: it answers if the load fails or is slow."""
        when_full = WhenFull.REFUSE if stale.windows else WhenFull.WAIT
        if_slow = self._policy.stale.if_slow
        try:
            if if_slow is not None and StaleWindow.IF_SLOW in stale.windows:
                loaded = await self._background_refresh.start_and_wait(
                    call.entry_key.key,
                    lambda: self._load_and_set(call, cached, when_full=when_full),
                    slow_after=if_slow.after,
                )
            else:
                loaded = await self._load_and_set(call, cached, when_full=when_full)
        except Exception as error:
            stale_answer: Answer[R] | None
            if isinstance(error, LoadLimitError) and when_full is WhenFull.REFUSE:
                # the load refused at a full limit, as a stale result can answer what it refused
                in_slow = StaleWindow.IF_SLOW in stale.windows
                status = CacheStatus.STALE_IF_SLOW if in_slow else CacheStatus.STALE_IF_ERROR
                stale_answer = stale.answer(status, answered_at=self._clock(), load_seconds=call.load_seconds)
            else:
                stale_answer = self._policy.stale_answer(stale, error, self._clock(), load_seconds=call.load_seconds)
            if stale_answer is None:
                raise
            self._hooks.on_error(ErrorEvent(Operation.LOAD, call.entry_key.key, error))
            return stale_answer
        if loaded is None:
            return stale.answer(CacheStatus.STALE_IF_SLOW, answered_at=self._clock(), load_seconds=0)
        return loaded

    async def _load_under_lock(self, call: _Call[R], cached: CachedResult[R]) -> Answer[R] | NotFoundAnswer:
        """One load of a key across processes: a caller that waited for the lock reads what the holder stored.

        Without the lock, as the backend fails, the call loads on its own.
        """
        key = call.entry_key.key
        try:
            # waits while another load of key holds it: with no timeout, a lease always comes
            lease = await self._leases.acquire((KeyPrefix.LOAD_LOCK + key,), self._policy.stampede.lock_ttl, key=key)
        except BackendError as error:
            self._hooks.on_error(ErrorEvent(Operation.LOAD_LOCK, key, error))
            return await self._load_and_set(call, cached)
        try:  # noqa: WPS229 - the read after the wait and the load hold the lock together
            # what the load this call waited for left: a result is a hit; a backend that fails now leaves cached as it was
            try:  # noqa: WPS505 - the read after the wait, inside the hold of the lock
                again = await self._call_results.get(call.entry_key, on_error=OnError.RAISE)
            except BackendError as error:
                self._hooks.on_error(ErrorEvent(Operation.GET, key, error))
                again = cached
            if isinstance(again.answer, Answer):
                return dataclasses.replace(again.answer, status=CacheStatus.HIT)
            if again.answer is None:
                return await self._load_and_set(call, again)
            return again.answer
        finally:
            if lease is not None:
                await lease.release()


@final
@dataclasses.dataclass(slots=True, kw_only=True)
class _Call[R]:
    # one call of a cached function
    entry_key: EntryKey
    load: AsyncLoad[R]
    load_seconds: float = 0  # how long the function ran for it, a failed load included
