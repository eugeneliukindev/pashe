from __future__ import annotations

from typing import TYPE_CHECKING, Self, final

from pashe._internal.async_.cache.loads import AsyncBackgroundTasks, AsyncLoadLimit, AsyncSharedLoads
from pashe._internal.async_.cache.revalidation import AsyncRevalidation
from pashe._internal.cache.answer import Answer, CallReporter, Expired, Found, Missed, NotFound
from pashe._internal.cache.context import active_memo, forget_answers, forget_every_answer, in_no_cache
from pashe._internal.cache.entry import OnOutage
from pashe._internal.cache.loads import Stopwatch, WhenFull
from pashe.errors import BackendError, NotFoundError
from pashe.hooks import CacheStatus, Failure, Hook, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe._internal.async_.cache.entries import AsyncEntries
    from pashe._internal.async_.locks.locking import AsyncLoadLocks
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.function import KeyAndTags


@final
class AsyncFunctionCache[R]:
    # The cache of one function: the order of what a call does. It answers from what its entries find, or
    # loads and keeps. Its policy decides, and it tells the hooks of what it works around.
    __slots__ = (
        "_clock",
        "_entries",
        "_hooks",
        "_key_prefix",
        "_load_limit",
        "_load_locks",
        "_policy",
        "_reporter",
        "_revalidation",
        "_shared_loads",
    )

    def __init__(
        self,
        policy: Policy,
        *,
        entries: AsyncEntries[R],
        load_locks: AsyncLoadLocks,
        background: AsyncBackgroundTasks,
        reporter: CallReporter,
        hooks: Hook,
        key_prefix: str,
        clock: Callable[[], float],
    ) -> None:
        """``key_prefix``: of the cache, which the keys of the errors it raises start with, as in the backend."""
        self._policy = policy
        self._entries = entries
        self._load_locks = load_locks
        self._reporter = reporter
        self._hooks = hooks
        self._key_prefix = key_prefix
        self._clock = clock

        self._shared_loads = AsyncSharedLoads()
        self._revalidation = AsyncRevalidation[R](
            load_locks=load_locks,
            background=background,
            slow_after=policy.stale.slow_after,
            revalidate_for=policy.stale.revalidate_for,
            hooks=hooks,
        )
        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load(
        self,
        key: str,
        tags: tuple[str, ...],
        load: AsyncLoad[R],
    ) -> R:
        call = _Call(key, tags, now=self._clock(), writes_at_start=self._entries.writes)
        answer: Answer[R] | NotFound | Missed | None = None
        try:
            answer = await self._answer(call, load)
        except Exception:
            answer = Missed(call.now, call.load_seconds)
            raise
        else:
            return self._result(key, answer)
        finally:
            # none when the call was cancelled: nobody waits for its answer
            if answer is not None:
                self._reporter.report(key, tags, answer)

    async def refresh(
        self,
        key: str,
        tags: tuple[str, ...],
        load: AsyncLoad[R],
    ) -> R:
        now = self._clock()
        call = _Call(key, tags, now=now, writes_at_start=self._entries.writes)
        found = await self._entries.pass_over(key, tags, now)
        stopwatch = Stopwatch()
        result = await self._load_limit.run(load, stopwatch, key=self._key_prefix + key, when_full=WhenFull.WAIT)
        forget_answers(self._entries.storage, [key])
        if not self._written_since(call):
            await self._entries.replace(found, result, load_seconds=stopwatch.seconds, now=self._clock())
        return result

    async def get(self, key: str, tags: tuple[str, ...]) -> R | None:
        """The fresh result alone, loading nothing; a failing backend raises unless the fallback answers."""
        now = self._clock()
        if in_no_cache():
            self._reporter.report(key, tags, Missed(now))
            return None
        found = await self._entries.find(key, tags, now, on_outage=OnOutage.RAISE)
        return self._fresh_result(key, tags, found, now=now)

    async def get_many(self, keys_and_tags: Sequence[KeyAndTags]) -> dict[str, R]:
        """The fresh results of the keys in one read; a key with none is left out."""
        now = self._clock()
        if in_no_cache():
            for missed in keys_and_tags:
                self._reporter.report(*missed, Missed(now))
            return {}
        every = await self._entries.find_many(keys_and_tags, now, on_outage=OnOutage.RAISE)
        fresh = {
            key: self._fresh_result(key, tags, found, now=now)
            for (key, tags), found in zip(keys_and_tags, every, strict=True)
        }
        return {key: result for key, result in fresh.items() if result is not None}

    async def set(
        self,
        key: str,
        tags: tuple[str, ...],
        result: R,
        *,
        ttl: float | None = None,
    ) -> None:
        """``ttl``: seconds in place of the ttl of the policy."""
        forget_answers(self._entries.storage, [key])
        await self._entries.put(key, tags, result, now=self._clock(), ttl=ttl)

    async def set_many(
        self,
        by_key_and_tags: Mapping[KeyAndTags, R],
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        """As set for each key, in one write of the backend."""
        forget_answers(self._entries.storage, [key for key, _ in by_key_and_tags])
        await self._entries.put_many(by_key_and_tags, self._clock(), ttl=ttl)

    async def add(
        self,
        key: str,
        tags: tuple[str, ...],
        result: R,
        *,
        ttl: float | None = None,
    ) -> bool:
        """Store result unless a call would answer from key now; whether it stored. ``ttl`` as in set."""
        forget_answers(self._entries.storage, [key])
        return await self._entries.add(key, tags, result, now=self._clock(), ttl=ttl)

    async def touch(
        self,
        key: str,
        tags: tuple[str, ...],
        *,
        ttl: float | None = None,
    ) -> bool:
        """Store the fresh result of key again, fresh for ttl from now; whether there was one."""
        found = await self._entries.find(key, tags, self._clock(), on_outage=OnOutage.RAISE)
        if not isinstance(found.answer, Answer):
            return False
        await self.set(key, tags, found.answer.result, ttl=ttl)
        return True

    async def delete(self, key: str) -> bool:
        forget_answers(self._entries.storage, [key])
        return await self._entries.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        forget_answers(self._entries.storage, keys)
        return await self._entries.delete_many(keys)

    async def invalidate_tags(self, tags: tuple[str, ...], *, invalidation: Invalidation = Invalidation.HARD) -> None:
        forget_every_answer()
        await self._entries.storage.invalidate_tags(tags, invalidation=invalidation)

    def _fresh_result(
        self,
        key: str,
        tags: tuple[str, ...],
        found: Found[R],
        *,
        now: float,
    ) -> R | None:
        """The result a get answers with: a fresh one, not one stale while it reloads."""
        answer: Answer[R] | NotFound | Missed | None = found.answer
        if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
            answer = Missed(now)
        self._reporter.report(key, tags, answer)
        return None if isinstance(answer, Missed) else self._result(key, answer)

    def _result(self, key: str, answer: Answer[R] | NotFound) -> R:
        if isinstance(answer, NotFound):
            raise NotFoundError(self._key_prefix + key)
        return answer.result

    async def _answer(self, call: _Call, load: AsyncLoad[R]) -> Answer[R] | NotFound:
        storage = self._entries.storage
        if in_no_cache():
            return await self._load_and_keep(call, await self._entries.pass_over(call.key, call.tags, call.now), load)

        memo = active_memo()
        remembered = None if memo is None else memo.get(storage, call.key)
        if remembered is not None:
            return remembered._replace(answered_at=call.now)

        if self._policy.stampede.share_loads:
            # a load that started before a write by hand or an invalidation is shared with no call after it
            share_key = (call.key, storage.invalidations, self._entries.writes)
            answer = await self._shared_loads.share(share_key, self._serve, call, load)
        else:
            answer = await self._serve(call, load)
        if memo is not None:
            memo.keep(storage, call.key, answer)
        return answer

    async def _serve(self, call: _Call, load: AsyncLoad[R]) -> Answer[R] | NotFound:
        found = await self._entries.find(call.key, call.tags, call.now, on_outage=OnOutage.WORK_AROUND)
        answer = found.answer
        if answer is not None:
            if isinstance(answer, Answer) and self._policy.should_revalidate(answer, call.now):
                await self._revalidate(call, found, load)
            return answer

        if found.expired is not None:
            return await self._serve_expired_or_load(call, found, load, expired=found.expired)
        if self._policy.stampede.lock_for > 0:
            return await self._load_under_lock(call, found, load)
        return await self._load_and_keep(call, found, load)

    async def _revalidate(
        self,
        call: _Call,
        found: Found[R],
        load: AsyncLoad[R],
    ) -> None:
        # apart from _serve, where what the lambda closes over would cost every hit
        await self._revalidation.start(
            call.key, lambda: self._load_and_keep(call.restarted(), found, load, when_full=WhenFull.REFUSE)
        )

    async def _load_and_keep(
        self,
        call: _Call,
        found: Found[R],
        load: AsyncLoad[R],
        *,
        when_full: WhenFull = WhenFull.WAIT,
    ) -> Answer[R]:
        stopwatch = Stopwatch()
        try:
            result = await self._load_limit.run(load, stopwatch, key=self._key_prefix + call.key, when_full=when_full)
        except Exception as error:
            if not self._policy.is_negative(error):
                raise
            if not self._written_since(call):
                await self._entries.keep_not_found(found, self._clock())
            raise NotFoundError(self._key_prefix + call.key) from error
        finally:
            call.load_seconds = stopwatch.seconds

        now = self._clock()
        stale_at = None
        if not self._written_since(call):
            stale_at = await self._entries.keep(found, result, load_seconds=call.load_seconds, now=now)
        return Answer(result, CacheStatus.MISS, now, call.load_seconds, stale_at)

    def _written_since(self, call: _Call) -> bool:
        """Whether a set or a delete by hand came while call loaded: what it loaded is old then."""
        return call.writes_at_start != self._entries.writes

    async def _load_under_lock(  # noqa: WPS231 - the lock, the read after it and the load in one place
        self,
        call: _Call,
        found: Found[R],
        load: AsyncLoad[R],
    ) -> Answer[R] | NotFound:
        try:
            lease = await self._load_locks.take_load(call.key, self._policy.stampede.lock_for)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.STAMPEDE_LOCK, call.key, error))
            return await self._load_and_keep(call, found, load)
        try:
            # The load before this one may have stored it. A load after this read stores with its
            # generations; with the backend failing, with those of the read before the lock.
            try:  # noqa: WPS505 - a read that fails loads all the same, and the lock is released either way
                now = self._clock()  # again: taking the lock may have waited for long
                found = await self._entries.find(call.key, call.tags, now, on_outage=OnOutage.RAISE)
            except BackendError as error:
                self._hooks.on_error(Failure(Operation.GET, call.key, error))
            else:
                if isinstance(found.answer, Answer):
                    return found.answer._replace(status=CacheStatus.HIT)
                if found.answer is not None:
                    return found.answer
            return await self._load_and_keep(call, found, load)
        finally:
            if lease is not None:
                await lease.release()

    async def _serve_expired_or_load(
        self,
        call: _Call,
        found: Found[R],
        load: AsyncLoad[R],
        *,
        expired: Expired[R],
    ) -> Answer[R]:
        """A result past its TTL that a window of Stale keeps: it answers if the load fails or is slow."""
        windows = self._policy.stale_windows(expired, call.now)
        when_full = WhenFull.REFUSE if windows.within_if_error or windows.within_if_slow else WhenFull.WAIT
        try:
            if windows.within_if_slow:
                loaded = await self._revalidation.wait_at_most_slow_after(
                    call.key,
                    apart=lambda: self._load_and_keep(call.restarted(), found, load, when_full=when_full),
                    within=lambda: self._load_and_keep(call, found, load, when_full=when_full),
                )
            else:
                loaded = await self._load_and_keep(call, found, load, when_full=when_full)
        except Exception as error:
            stale_answer = self._policy.stale_answer(
                expired, error, self._clock(), windows=windows, load_seconds=call.load_seconds, when_full=when_full
            )
            if stale_answer is None:
                raise
            self._hooks.on_error(Failure(Operation.LOAD, call.key, error))
            return stale_answer
        if loaded is None:
            return expired.answer(CacheStatus.STALE_IF_SLOW, answered_at=self._clock(), load_seconds=call.load_seconds)
        return loaded


type AsyncLoad[R] = Callable[[], Awaitable[R]]


@final
class _Call:
    # one call of a cached function, as it goes from the read to the store
    __slots__ = ("key", "load_seconds", "now", "tags", "writes_at_start")

    def __init__(
        self,
        key: str,
        tags: tuple[str, ...],
        *,
        now: float,
        writes_at_start: int,
    ) -> None:
        self.key = key
        self.tags = tags
        self.now = now
        self.writes_at_start = writes_at_start

        # how long the function ran for it, a failed load included
        self.load_seconds: float = 0

    def restarted(self) -> Self:
        """The same call for a load apart from it, which times itself."""
        return type(self)(self.key, self.tags, now=self.now, writes_at_start=self.writes_at_start)
