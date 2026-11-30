from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.async_.cache.revalidation import AsyncRevalidation
from pashe._internal.async_.tasks import AsyncBackgroundTasks, AsyncLoadLimit, AsyncSharedLoads
from pashe._internal.cache.answer import Answer, Expired, Found, NotFound
from pashe._internal.cache.call import Call, CallReporter, Stopwatch, WhenFull, active_memo, in_no_cache
from pashe._internal.cache.entry import OnOutage
from pashe.errors import BackendError, NotFoundError
from pashe.hooks import CacheStatus, Failure, Hook, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe._internal.async_.cache.entries import AsyncEntries
    from pashe._internal.async_.locks.locking import AsyncLoadLocks
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys import KeyAndTags


@final
class AsyncFunctionCache[R]:
    # The cache of one function: the order of what a call does. It answers from what its entries find, or
    # loads and keeps. Its policy decides, and it tells the hooks of what it works around.
    __slots__ = (
        "_changes",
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

        # the sets and deletes by hand in this process: a load that started before one stores
        # nothing, and is shared with no call after it
        self._changes = 0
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
        now = self._clock()
        memo = None if in_no_cache() else active_memo()
        remembered = None if memo is None else memo.get((self._entries.storage, key))
        if remembered is not None:
            return self._answer_with(key, tags, remembered._replace(answered_at=now))

        call = Call(key, tags, now, self._changes)
        answer: Answer[R] | NotFound
        try:
            if in_no_cache():
                answer = await self._load_and_keep(call, await self._entries.pass_over(key, tags, now), load)
            elif self._policy.stampede.share_loads:
                share_key = (
                    key,
                    self._entries.storage.invalidations,
                    self._changes,
                )
                answer = await self._shared_loads.share(share_key, functools.partial(self._serve, call, load))
            else:
                answer = await self._serve(call, load)
        except Exception:
            self._reporter.report(key, tags, CacheStatus.MISS, now=now, load_seconds=call.load_seconds)
            raise
        if memo is not None:
            memo[self._entries.storage, key] = (
                answer._replace(status=CacheStatus.HIT, load_seconds=0) if isinstance(answer, Answer) else answer
            )
        return self._answer_with(key, tags, answer)

    async def refresh(
        self,
        key: str,
        tags: tuple[str, ...],
        load: AsyncLoad[R],
    ) -> R:
        now = self._clock()
        call = Call(key, tags, now, self._changes)
        found = await self._entries.pass_over(key, tags, now)
        stopwatch = Stopwatch()
        result = await self._load_limit.run(load, stopwatch, key=self._key_prefix + key, when_full=WhenFull.WAIT)
        self._entries.storage.forget(key)
        if not self._changed_since(call):
            await self._entries.replace(found, result, load_seconds=stopwatch.seconds, now=self._clock())
        return result

    async def get(self, key: str, tags: tuple[str, ...]) -> R | None:
        """The fresh result alone, loading nothing; a failing backend raises unless the fallback answers."""
        now = self._clock()
        if in_no_cache():
            self._reporter.report(key, tags, CacheStatus.MISS, now=now)
            return None
        found = await self._entries.find(key, tags, now, on_outage=OnOutage.RAISE)
        return self._fresh_result(key, tags, found, now=now)

    async def get_many(self, keys_and_tags: Sequence[KeyAndTags]) -> dict[str, R]:
        """The fresh results of the keys in one read; a key with none is left out."""
        now = self._clock()
        if in_no_cache():
            for missed in keys_and_tags:
                self._reporter.report(*missed, CacheStatus.MISS, now=now)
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
        # before the write: a load that ends after it must not overwrite it
        self._changes += 1
        await self._entries.put(key, tags, result, now=self._clock(), ttl=ttl)

    async def set_many(
        self,
        by_key_and_tags: Mapping[KeyAndTags, R],
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        """As set for each key, in one write of the backend."""
        self._changes += 1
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
        self._changes += 1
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
        self._changes += 1
        return await self._entries.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        self._changes += 1
        return await self._entries.delete_many(keys)

    async def invalidate_tags(self, tags: tuple[str, ...], *, invalidation: Invalidation = Invalidation.HARD) -> None:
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
        answer = found.answer
        if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
            self._reporter.report(key, tags, CacheStatus.MISS, now=now)
            return None
        return self._answer_with(key, tags, answer)

    def _answer_with(
        self,
        key: str,
        tags: tuple[str, ...],
        answer: Answer[R] | NotFound,
    ) -> R:
        if isinstance(answer, NotFound):
            self._reporter.report(key, tags, answer.status, now=answer.answered_at)
            raise NotFoundError(self._key_prefix + key)
        self._reporter.report(
            key,
            tags,
            answer.status,
            now=answer.answered_at,
            load_seconds=answer.load_seconds,
            stale_at=answer.stale_at,
        )
        return answer.result

    async def _serve(self, call: Call, load: AsyncLoad[R]) -> Answer[R] | NotFound:
        found = await self._entries.find(call.key, call.tags, call.now, on_outage=OnOutage.WORK_AROUND)
        answer = found.answer
        if answer is not None:
            if isinstance(answer, Answer) and self._policy.should_revalidate(answer, call.now):
                load_and_keep = functools.partial(
                    self._load_and_keep, found=found, load=load, when_full=WhenFull.REFUSE
                )
                await self._revalidation.start(call, load_and_keep)
            return answer

        if found.expired is not None:
            return await self._serve_expired_or_load(call, found, load, expired=found.expired)
        if self._policy.stampede.lock_for > 0:
            return await self._load_under_lock(call, found, load)
        return await self._load_and_keep(call, found, load)

    async def _load_and_keep(
        self,
        call: Call,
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
            if not self._changed_since(call):
                await self._entries.keep_not_found(found, self._clock())
            raise NotFoundError(self._key_prefix + call.key) from error
        finally:
            call.load_seconds = stopwatch.seconds

        now = self._clock()
        stale_at = None
        if not self._changed_since(call):
            stale_at = await self._entries.keep(found, result, load_seconds=call.load_seconds, now=now)
        return Answer(result, CacheStatus.MISS, now, call.load_seconds, stale_at)

    def _changed_since(self, call: Call) -> bool:
        """Whether a set or a delete by hand came while call loaded: what it loaded is old then."""
        return call.changes_at_start != self._changes

    async def _load_under_lock(  # noqa: WPS231 - the lock, the read after it and the load in one place
        self,
        call: Call,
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
        call: Call,
        found: Found[R],
        load: AsyncLoad[R],
        *,
        expired: Expired[R],
    ) -> Answer[R]:
        """A result past its TTL that a window of Stale keeps: it answers if the load fails or is slow."""
        windows = self._policy.stale_windows(expired, call.now)
        when_full = WhenFull.REFUSE if windows.within_if_error or windows.within_if_slow else WhenFull.WAIT
        load_and_keep = functools.partial(self._load_and_keep, found=found, load=load, when_full=when_full)
        try:
            if windows.within_if_slow:
                loaded = await self._revalidation.wait_at_most_slow_after(call, load_and_keep)
            else:
                loaded = await load_and_keep(call)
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
