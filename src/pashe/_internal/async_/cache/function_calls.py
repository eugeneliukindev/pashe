from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, final

from pashe._internal.async_.cache.loads import AsyncLoadLimit, AsyncSharedLoads
from pashe._internal.cache.answer import (
    Answer,
    CachedResult,
    CallReporter,
    Miss,
    NotFound,
    StaleResult,
    StaleWindow,
    result_of,
)
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe._internal.cache.loads import Stopwatch, WhenFull
from pashe.errors import BackendError, NotFoundError
from pashe.hooks import CacheStatus, Failure, Hook, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.async_.cache.background_refresh import AsyncBackgroundRefresh
    from pashe._internal.async_.cache.cached_results import AsyncCachedResults
    from pashe._internal.async_.locks.leases import AsyncLeases
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.function import EntryKey

type AsyncLoad[R] = Callable[[], Awaitable[R]]


@final
class AsyncFunctionCalls[R]:
    # The calls of one function: the order of what a call does. It answers from what is cached, or loads
    # and sets. Its policy decides, and the hooks hear of what it works around.
    __slots__ = (
        "_background_refresh",
        "_cached_results",
        "_clock",
        "_hooks",
        "_key_prefix",
        "_leases",
        "_load_limit",
        "_policy",
        "_reporter",
        "_shared_loads",
    )

    def __init__(
        self,
        policy: Policy,
        *,
        cached_results: AsyncCachedResults[R],
        leases: AsyncLeases,
        background_refresh: AsyncBackgroundRefresh[R],
        reporter: CallReporter,
        hooks: Hook,
        key_prefix: str,
        clock: Callable[[], float],
    ) -> None:
        """``key_prefix``: of the cache, which the keys of the errors it raises start with, as in the backend."""
        self._policy = policy
        self._cached_results = cached_results
        self._leases = leases
        self._background_refresh = background_refresh
        self._reporter = reporter
        self._hooks = hooks
        self._key_prefix = key_prefix
        self._clock = clock

        self._shared_loads = AsyncSharedLoads()
        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load(self, entry_key: EntryKey, load: AsyncLoad[R]) -> R:
        call = _Call(entry_key=entry_key, load=load)
        answer: Answer[R] | NotFound | Miss | None = None
        try:
            answer = await self._answer(call)
        except Exception:
            answer = Miss(load_seconds=call.load_seconds)
            raise
        else:
            return result_of(answer)
        finally:
            # none when the call was cancelled: nobody waits for its answer
            if answer is not None:
                self._reporter.report(entry_key, answer)

    async def refresh(self, entry_key: EntryKey, load: AsyncLoad[R]) -> R:
        cached = await self._cached_results.get_uncached(entry_key)
        stopwatch = Stopwatch()
        result = await self._load_limit.run(
            load, stopwatch, key=self._key_prefix + entry_key.key, when_full=WhenFull.WAIT
        )
        await self._cached_results.set_refreshed(cached, result, load_seconds=stopwatch.seconds)
        return result

    async def _answer(self, call: _Call[R]) -> Answer[R] | NotFound:
        entry_key = call.entry_key
        if in_no_cache():
            return await self._load(call, await self._cached_results.get_uncached(entry_key))

        changes = self._cached_results.changes
        remembers = changes.remembers
        remembered = changes.get_remembered(entry_key) if remembers else None
        if remembered is not None:
            return remembered

        state = changes.get_state(entry_key.key)
        if self._policy.stampede.share_loads:
            # a load that started before a write by hand or an invalidation is shared with no call after it
            answer = await self._shared_loads.share((entry_key.key, state), self._serve, call)
        else:
            answer = await self._serve(call)
        if remembers:
            changes.remember(entry_key, answer, state=state)
        return answer

    async def _load(
        self,
        call: _Call[R],
        cached: CachedResult[R],
        *,
        when_full: WhenFull = WhenFull.WAIT,
    ) -> Answer[R]:
        key = self._key_prefix + call.entry_key.key
        stopwatch = Stopwatch()
        try:
            result = await self._load_limit.run(call.load, stopwatch, key=key, when_full=when_full)
        except Exception as error:
            if not self._policy.is_not_found(error):
                raise
            await self._cached_results.set_not_found(cached)
            raise NotFoundError(key) from error
        finally:
            call.load_seconds = stopwatch.seconds
        return await self._cached_results.set(cached, result, load_seconds=stopwatch.seconds)

    async def _serve(self, call: _Call[R]) -> Answer[R] | NotFound:
        cached = await self._cached_results.get(call.entry_key, on_error=OnError.IGNORE)
        answer = cached.answer
        if answer is not None:
            if isinstance(answer, Answer) and self._policy.should_refresh(answer):
                await self._refresh_in_background(call, cached)
            return answer

        if cached.stale is not None:
            return await self._serve_stale_or_load(call, cached, cached.stale)
        if self._policy.stampede.lock_for > 0:
            return await self._load_under_lock(call, cached)
        return await self._load(call, cached)

    async def _refresh_in_background(self, call: _Call[R], cached: CachedResult[R]) -> None:
        # apart from _serve, where what the lambda closes over would cost every hit
        await self._background_refresh.start(
            call.entry_key.key, lambda: self._load(call, cached, when_full=WhenFull.REFUSE)
        )

    async def _serve_stale_or_load(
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
                loaded = await self._background_refresh.wait(
                    call.entry_key.key,
                    lambda: self._load(call, cached, when_full=when_full),
                    slow_after=if_slow.after,
                )
            else:
                loaded = await self._load(call, cached, when_full=when_full)
        except Exception as error:
            stale_answer = self._policy.stale_answer(
                stale, error, self._clock(), load_seconds=call.load_seconds, when_full=when_full
            )
            if stale_answer is None:
                raise
            self._hooks.on_error(Failure(Operation.LOAD, call.entry_key.key, error))
            return stale_answer
        if loaded is None:
            return stale.answer(CacheStatus.STALE_IF_SLOW, answered_at=self._clock(), load_seconds=0)
        return loaded

    async def _load_under_lock(self, call: _Call[R], cached: CachedResult[R]) -> Answer[R] | NotFound:
        key = call.entry_key.key
        try:
            lease = await self._leases.acquire_load(key, self._policy.stampede.lock_for)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.LOAD_LOCK, key, error))
            return await self._load(call, cached)
        try:
            cached = await self._get_again(call, cached)
            return await self._load(call, cached) if cached.answer is None else cached.answer
        finally:
            if lease is not None:
                await lease.release()

    async def _get_again(self, call: _Call[R], cached: CachedResult[R]) -> CachedResult[R]:
        """What the load this call waited for left, a result as a hit; cached itself if the backend fails now."""
        try:
            again = await self._cached_results.get(call.entry_key, on_error=OnError.RAISE)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.GET, call.entry_key.key, error))
            return cached
        if isinstance(again.answer, Answer):
            return dataclasses.replace(again, answer=dataclasses.replace(again.answer, status=CacheStatus.HIT))
        return again


@final
@dataclasses.dataclass(slots=True, kw_only=True)
class _Call[R]:
    # one call of a cached function
    entry_key: EntryKey
    load: AsyncLoad[R]
    load_seconds: float = 0  # how long the function ran for it, a failed load included
