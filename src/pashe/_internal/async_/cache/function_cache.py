from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.async_.cache.revalidation import AsyncRevalidation
from pashe._internal.async_.tasks import AsyncLoadLimit, AsyncSharedLoads
from pashe._internal.cache.call import Answer, Call, Stopwatch, WhenFull, active_memo, in_no_cache
from pashe._internal.cache.entry import Place
from pashe.errors import BackendError, NotFoundError
from pashe.hooks import CacheStatus, Failure, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.async_.locks.locking import AsyncLoadLocks
    from pashe._internal.async_.tasks import AsyncBackgroundTasks
    from pashe._internal.cache.call import CallReporter
    from pashe._internal.cache.entry import Encoded, Lookup, Stored
    from pashe._internal.cache.entry_format import EntryFormat
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys import KeyAndTags
    from pashe.hooks import Hook


@final
class AsyncFunctionCache[R]:
    # The cache of one function: answers from what its storage finds, or loads and keeps. Its
    # policy decides, its format encodes, and it tells the hooks of what it works around.
    __slots__ = (
        "_changes",
        "_clock",
        "_entry_format",
        "_hooks",
        "_key_prefix",
        "_load_limit",
        "_load_locks",
        "_policy",
        "_reporter",
        "_revalidation",
        "_shared_loads",
        "_storage",
    )

    def __init__(  # noqa: PLR0913, WPS211 - the parts of a cached function, and the clock they read once a call
        self,
        policy: Policy,
        *,
        storage: AsyncStorage,
        entry_format: EntryFormat,
        load_locks: AsyncLoadLocks,
        background: AsyncBackgroundTasks,
        reporter: CallReporter,
        hooks: Hook,
        key_prefix: str,
        clock: Callable[[], float],
    ) -> None:
        """``key_prefix``: of the cache, which the keys of the errors it raises start with, as in the backend."""
        self._policy = policy
        self._storage = storage
        self._entry_format = entry_format
        self._load_locks = load_locks
        self._reporter = reporter
        self._hooks = hooks
        self._key_prefix = key_prefix
        self._clock = clock

        # the sets and deletes by hand in this process: a load that started before one stores
        # nothing, and is shared with no call after it
        self._changes = 0
        self._shared_loads = AsyncSharedLoads()
        self._revalidation = AsyncRevalidation(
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
        remembered = None if memo is None else memo.get((self._storage, key))
        if remembered is not None:
            return self._answer_with(key, tags, remembered._replace(answered_at=now))

        call = Call(key, tags, now, self._changes)
        try:
            if in_no_cache():
                answer = await self._load_and_store(call, await self._storage.lookup(key, tags, now), load)
            elif self._policy.stampede.share_loads:
                share_key = (
                    key,
                    self._storage.invalidations,
                    self._changes,
                )
                answer = await self._shared_loads.share(share_key, functools.partial(self._serve, call, load))
            else:
                answer = await self._serve(call, load)
        except Exception:
            self._reporter.report(key, tags, CacheStatus.MISS, now=now, load_seconds=call.load_seconds)
            raise
        if memo is not None:
            kept = answer if answer.status is CacheStatus.NOT_FOUND else answer._replace(status=CacheStatus.HIT)
            memo[self._storage, key] = kept._replace(load_seconds=0)
        return self._answer_with(key, tags, answer)

    async def refresh(
        self,
        key: str,
        tags: tuple[str, ...],
        load: AsyncLoad[R],
    ) -> R:
        now = self._clock()
        call = Call(key, tags, now, self._changes)
        lookup = await self._storage.lookup(key, tags, now)
        stopwatch = Stopwatch()
        result = await self._load_limit.run(load, stopwatch, key=self._key_prefix + key, when_full=WhenFull.WAIT)
        self._storage.forget(key)
        encoded = self._entry_format.encode_loaded(result, load_seconds=stopwatch.seconds, key=key, now=self._clock())
        if self._changed_since(call):
            return result
        if encoded is not None:
            await self._storage.store(lookup, encoded)
        elif lookup.place is Place.BACKEND:
            # the old result must not answer after a refresh; the fallback keeps none
            await self._storage.delete(key)
        return result

    async def get(self, key: str, tags: tuple[str, ...]) -> R | None:
        """The fresh result alone, loading nothing; a failing backend raises unless the fallback answers."""
        now = self._clock()
        if in_no_cache():
            self._reporter.report(key, tags, CacheStatus.MISS, now=now)
            return None
        return self._fresh_result(key, tags, await self._storage.get(key, tags, now), now=now)

    async def get_many(self, keys_and_tags: Sequence[KeyAndTags]) -> dict[str, R]:
        """The fresh results of the keys in one read; a key with none is left out."""
        now = self._clock()
        if in_no_cache():
            for missed in keys_and_tags:
                self._reporter.report(*missed, CacheStatus.MISS, now=now)
            return {}
        lookups = await self._storage.get_many(keys_and_tags, now)
        found = {
            key: self._fresh_result(key, tags, lookup, now=now)
            for (key, tags), lookup in zip(keys_and_tags, lookups, strict=True)
        }
        return {key: result for key, result in found.items() if result is not None}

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
        encoded = self._entry_format.encode(result, key=key, now=self._clock(), ttl=ttl)
        if encoded is None:
            await self._storage.delete(key)
            return
        await self._storage.set(key, tags, encoded)

    async def set_many(
        self,
        by_key_and_tags: Mapping[KeyAndTags, R],
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        """As set for each key, in one write of the backend."""
        self._changes += 1
        now = self._clock()
        every = {
            key_and_tags: self._entry_format.encode(result, key=key_and_tags.key, now=now, ttl=ttl)
            for key_and_tags, result in by_key_and_tags.items()
        }
        kept = {key_and_tags: encoded for key_and_tags, encoded in every.items() if encoded is not None}
        unstored = [key for key, _ in every.keys() - kept.keys()]
        if unstored:
            await self._storage.delete_many(unstored)
        if kept:
            await self._storage.set_many(kept)

    async def add(
        self,
        key: str,
        tags: tuple[str, ...],
        result: R,
        *,
        ttl: float | None = None,
    ) -> bool:
        """Store result unless a call would answer from key now; whether it stored. ``ttl`` as in set."""
        now = self._clock()
        encoded = self._entry_format.encode(result, key=key, now=now, ttl=ttl)
        if encoded is None:
            return False
        self._changes += 1
        return await self._storage.add(key, tags, encoded, now=now, is_live=functools.partial(self._answers, now=now))

    async def touch(
        self,
        key: str,
        tags: tuple[str, ...],
        *,
        ttl: float | None = None,
    ) -> bool:
        """Store the fresh result of key again, fresh for ttl from now; whether there was one."""
        now = self._clock()
        answer = self._policy.answer_for(self._entry_format.decode(await self._storage.get(key, tags, now)), now)
        if answer is None or answer.status is CacheStatus.NOT_FOUND:
            return False
        await self.set(key, tags, answer.result, ttl=ttl)  # type: ignore[arg-type]  # decoded as the return type
        return True

    async def delete(self, key: str) -> bool:
        self._changes += 1
        return await self._storage.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        self._changes += 1
        return await self._storage.delete_many(keys)

    async def invalidate_tags(self, tags: tuple[str, ...], *, invalidation: Invalidation = Invalidation.HARD) -> None:
        await self._storage.invalidate_tags(tags, invalidation=invalidation)

    def _fresh_result(
        self,
        key: str,
        tags: tuple[str, ...],
        lookup: Lookup,
        *,
        now: float,
    ) -> R | None:
        """The result a get answers with: a fresh one, not one stale while it reloads."""
        answer = self._policy.answer_for(self._entry_format.decode(lookup), now, fresh_status=lookup.fresh_status)
        if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
            self._reporter.report(key, tags, CacheStatus.MISS, now=now)
            return None
        return self._answer_with(key, tags, answer)

    def _answers(self, lookup: Lookup, now: float) -> bool:
        """Whether a call would answer from what lookup found, fresh or stale."""
        return self._policy.answer_for(self._entry_format.decode(lookup), now) is not None

    def _answer_with(
        self,
        key: str,
        tags: tuple[str, ...],
        answer: Answer,
    ) -> R:
        self._reporter.report(
            key,
            tags,
            answer.status,
            now=answer.answered_at,
            load_seconds=answer.load_seconds,
            stale_at=answer.stale_at,
        )
        if answer.status is CacheStatus.NOT_FOUND:
            raise NotFoundError(self._key_prefix + key)
        return answer.result  # type: ignore[return-value]  # decoded as the return type

    async def _serve(self, call: Call, load: AsyncLoad[R]) -> Answer:
        lookup = await self._storage.lookup(call.key, call.tags, call.now)
        stored = self._entry_format.decode(lookup)
        answer = self._policy.answer_for(stored, call.now, fresh_status=lookup.fresh_status)
        if answer is not None:
            if self._policy.should_revalidate(answer, call.now):
                load_and_store = functools.partial(
                    self._load_and_store, lookup=lookup, load=load, when_full=WhenFull.REFUSE
                )
                await self._revalidation.start(call, load_and_store)
            return answer

        if stored is not None and not stored.entry.negative:
            return await self._serve_stale_or_load(call, lookup, load, stored=stored)
        if self._policy.stampede.lock_for > 0:
            return await self._load_under_lock(call, lookup, load)
        return await self._load_and_store(call, lookup, load)

    async def _load_and_store(
        self,
        call: Call,
        lookup: Lookup,
        load: AsyncLoad[R],
        *,
        when_full: WhenFull = WhenFull.WAIT,
    ) -> Answer:
        stopwatch = Stopwatch()
        try:
            result = await self._load_limit.run(load, stopwatch, key=self._key_prefix + call.key, when_full=when_full)
        except Exception as error:
            if not self._policy.is_negative(error):
                raise
            await self._store_unless_changed(call, lookup, self._entry_format.encode_not_found(self._clock()))
            raise NotFoundError(self._key_prefix + call.key) from error
        finally:
            call.load_seconds = stopwatch.seconds

        now = self._clock()
        encoded = self._entry_format.encode_loaded(result, load_seconds=call.load_seconds, key=call.key, now=now)
        kept = await self._store_unless_changed(call, lookup, encoded)
        stale_at = encoded.entry.stale_at if kept and encoded is not None else None
        return Answer(result, CacheStatus.MISS, now, call.load_seconds, stale_at)

    def _changed_since(self, call: Call) -> bool:
        """Whether a set or a delete by hand came while call loaded: what it loaded is old then."""
        return call.changes_at_start != self._changes

    async def _store_unless_changed(
        self,
        call: Call,
        lookup: Lookup,
        encoded: Encoded | None,
    ) -> bool:
        """Whether it kept encoded."""
        if encoded is None or self._changed_since(call):
            return False
        return await self._storage.store(lookup, encoded)

    async def _load_under_lock(  # noqa: WPS231 - the lock, the read after it and the load in one place
        self,
        call: Call,
        lookup: Lookup,
        load: AsyncLoad[R],
    ) -> Answer:
        try:
            lease = await self._load_locks.take_load(call.key, self._policy.stampede.lock_for)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.STAMPEDE_LOCK, call.key, error))
            return await self._load_and_store(call, lookup, load)
        try:
            # The load before this one may have stored it. A load after this read stores with its
            # generations; with the backend failing, with those of the read before the lock.
            try:  # noqa: WPS505 - a read that fails loads all the same, and the lock is released either way
                now = self._clock()  # again: taking the lock may have waited for long
                lookup = await self._storage.get(call.key, call.tags, now)
            except BackendError as error:
                self._hooks.on_error(Failure(Operation.GET, call.key, error))
            else:
                answer = self._policy.answer_for(self._entry_format.decode(lookup), now)
                if answer is not None:
                    hit = answer.status is not CacheStatus.NOT_FOUND
                    return answer._replace(status=CacheStatus.HIT) if hit else answer
            return await self._load_and_store(call, lookup, load)
        finally:
            if lease is not None:
                await lease.release()

    async def _serve_stale_or_load(
        self,
        call: Call,
        lookup: Lookup,
        load: AsyncLoad[R],
        *,
        stored: Stored,
    ) -> Answer:
        """A result past its TTL that a window of Stale keeps: it answers if the load fails or is slow."""
        windows = self._policy.stale_windows(stored, call.now)
        when_full = WhenFull.REFUSE if windows.within_if_error or windows.within_if_slow else WhenFull.WAIT
        load_and_store = functools.partial(self._load_and_store, lookup=lookup, load=load, when_full=when_full)
        try:
            if windows.within_if_slow:
                loaded = await self._revalidation.wait_at_most_slow_after(call, load_and_store)
            else:
                loaded = await load_and_store(call)
        except Exception as error:
            stale_answer = self._policy.stale_answer(
                stored, error, self._clock(), windows=windows, load_seconds=call.load_seconds, when_full=when_full
            )
            if stale_answer is None:
                raise
            self._hooks.on_error(Failure(Operation.LOAD, call.key, error))
            return stale_answer
        if loaded is None:
            return Answer.of(
                stored, CacheStatus.STALE_IF_SLOW, answered_at=self._clock(), load_seconds=call.load_seconds
            )
        return loaded


type AsyncLoad[R] = Callable[[], Awaitable[R]]
