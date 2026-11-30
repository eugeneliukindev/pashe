from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.async_.cache.revalidation import AsyncRevalidation
from pashe._internal.async_.tasks import AsyncLoadLimit, AsyncSharedLoads, aload_within
from pashe._internal.cache.call import Answer, Call, Stopwatch, active_memo, in_no_cache
from pashe.errors import BackendError, NotFoundError
from pashe.hooks import CacheStatus, Failure, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.async_.locks.locking import AsyncLoadLocks
    from pashe._internal.async_.tasks import AsyncBackgroundTasks
    from pashe._internal.cache.call import CallReporter
    from pashe._internal.cache.entry import EntryFormat, Lookup, Stored
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys import KeyAndTags
    from pashe.hooks import Hook


@final
class AsyncFunctionCache[R]:
    # The cache of one function: answers from what its storage finds, or loads and keeps. Its
    # policy decides, its format encodes, and it tells the hooks of what it works around.
    __slots__ = (
        "_changes",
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

    def __init__(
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
    ) -> None:
        """``key_prefix``: of the cache, which the keys of the errors it raises start with, as in the backend."""
        self._policy = policy
        self._storage = storage
        self._entry_format = entry_format
        self._load_locks = load_locks
        self._reporter = reporter
        self._hooks = hooks
        self._key_prefix = key_prefix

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
        self._load_limit = AsyncLoadLimit(policy.load.max_at_once)

    async def get_or_load(
        self,
        key: str,
        tags: tuple[str, ...],
        load: AsyncLoad[R],
    ) -> R:
        memo = None if in_no_cache() else active_memo()
        remembered = None if memo is None else memo.get((self._storage, key))
        if remembered is not None:
            return self._answer_with(key, tags, remembered)

        call = Call(key, tags, self._changes, Stopwatch())
        try:
            if in_no_cache():
                answer = await self._load_and_store(call, await self._storage.lookup(key, tags), load)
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
            self._reporter.report(key, tags, CacheStatus.MISS, load_seconds=call.stopwatch.seconds)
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
        call = Call(key, tags, self._changes, Stopwatch())
        lookup = await self._storage.lookup(key, tags)
        result = await self._load_in_slot(call, load, has_stale_answer=False)
        self._storage.forget(key)
        stored = self._entry_format.encode_loaded(result, load_seconds=call.stopwatch.seconds, key=key)
        if self._changed_since(call):
            return result
        if stored is not None:
            await self._storage.store(lookup, stored)
        elif not lookup.from_fallback:
            # the old result must not answer after a refresh; the fallback keeps none
            await self._storage.delete(key)
        return result

    async def get(self, key: str, tags: tuple[str, ...]) -> R | None:
        """The fresh result alone, loading nothing; a failing backend raises unless the fallback answers."""
        if in_no_cache():
            self._reporter.report(key, tags, CacheStatus.MISS)
            return None
        return self._fresh_result(key, tags, await self._storage.get(key, tags))

    async def get_many(self, keys_and_tags: Sequence[KeyAndTags]) -> dict[str, R]:
        """The fresh results of the keys in one read; a key with none is left out."""
        if in_no_cache():
            for missed in keys_and_tags:
                self._reporter.report(*missed, CacheStatus.MISS)
            return {}
        lookups = await self._storage.get_many(keys_and_tags)
        found = {
            key: self._fresh_result(key, tags, lookup)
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
        stored = self._entry_format.encode(result, key=key, ttl=ttl)
        if stored is None:
            await self._storage.delete(key)
            return
        await self._storage.set(key, tags, stored)

    async def set_many(
        self,
        by_key_and_tags: Mapping[KeyAndTags, R],
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        """As set for each key, in one write of the backend."""
        self._changes += 1
        encoded = {
            key_and_tags: self._entry_format.encode(result, key=key_and_tags.key, ttl=ttl)
            for key_and_tags, result in by_key_and_tags.items()
        }
        kept = {key_and_tags: stored for key_and_tags, stored in encoded.items() if stored is not None}
        unstored = [key for key, _ in encoded.keys() - kept.keys()]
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
        stored = self._entry_format.encode(result, key=key, ttl=ttl)
        if stored is None:
            return False
        self._changes += 1
        return await self._storage.add(key, tags, stored, is_live=self._answers)

    async def touch(
        self,
        key: str,
        tags: tuple[str, ...],
        *,
        ttl: float | None = None,
    ) -> bool:
        """Store the fresh result of key again, fresh for ttl from now; whether there was one."""
        answer = self._policy.answer_for(self._entry_format.decode(await self._storage.get(key, tags)))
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
    ) -> R | None:
        """The result a get answers with: a fresh one, not one stale while it reloads."""
        answer = self._policy.answer_for(self._entry_format.decode(lookup), fresh_status=lookup.fresh_status)
        if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
            self._reporter.report(key, tags, CacheStatus.MISS)
            return None
        return self._answer_with(key, tags, answer)

    def _answers(self, lookup: Lookup) -> bool:
        """Whether a call would answer from what lookup found, fresh or stale."""
        return self._policy.answer_for(self._entry_format.decode(lookup)) is not None

    def _answer_with(
        self,
        key: str,
        tags: tuple[str, ...],
        answer: Answer,
    ) -> R:
        self._reporter.report(key, tags, answer.status, load_seconds=answer.load_seconds, stale_at=answer.stale_at)
        if answer.status is CacheStatus.NOT_FOUND:
            raise NotFoundError(self._key_prefix + key)
        return answer.result  # type: ignore[return-value]  # decoded as the return type

    async def _serve(self, call: Call, load: AsyncLoad[R]) -> Answer:
        lookup = await self._storage.lookup(call.key, call.tags)
        stored = self._entry_format.decode(lookup)
        answer = self._policy.answer_for(stored, fresh_status=lookup.fresh_status)
        if answer is not None:
            if self._policy.should_revalidate(answer):
                load_and_store = functools.partial(
                    self._load_and_store, lookup=lookup, load=load, has_stale_answer=True
                )
                await self._revalidation.start(call, load_and_store)
            return answer

        if stored is not None and not stored.entry.negative:
            return await self._serve_stale_or_load(call, lookup, load, stored=stored)
        if self._policy.stampede.lock_for > 0:
            return await self._load_under_lock(call, lookup, load)
        return await self._load_and_store(call, lookup, load)

    async def _load_in_slot(
        self,
        call: Call,
        load: AsyncLoad[R],
        *,
        has_stale_answer: bool,
    ) -> R:
        """A stale result that can answer skips a full limit of loads; Load.timeout counts the wait for a place too."""
        in_slot = functools.partial(self._load_in_place, call, load, wait=not has_stale_answer)
        return await aload_within(self._policy.load.timeout, in_slot, self._key_prefix + call.key)

    async def _load_in_place(
        self,
        call: Call,
        load: AsyncLoad[R],
        *,
        wait: bool,
    ) -> R:
        async with self._load_limit.slot(wait=wait):
            with call.stopwatch:
                return await load()

    async def _load_and_store(
        self,
        call: Call,
        lookup: Lookup,
        load: AsyncLoad[R],
        *,
        has_stale_answer: bool = False,
    ) -> Answer:
        try:
            result = await self._load_in_slot(call, load, has_stale_answer=has_stale_answer)
        except Exception as error:
            if not self._policy.is_negative(error):
                raise
            await self._store_unless_changed(call, lookup, self._entry_format.encode_not_found())
            raise NotFoundError(self._key_prefix + call.key) from error

        stored = self._entry_format.encode_loaded(result, load_seconds=call.stopwatch.seconds, key=call.key)
        kept = await self._store_unless_changed(call, lookup, stored)
        stale_at = stored.entry.stale_at if kept and stored is not None else None
        return Answer(result, CacheStatus.MISS, call.stopwatch.seconds, stale_at)

    def _changed_since(self, call: Call) -> bool:
        """Whether a set or a delete by hand came while call loaded: what it loaded is old then."""
        return call.changes_at_start != self._changes

    async def _store_unless_changed(
        self,
        call: Call,
        lookup: Lookup,
        stored: Stored | None,
    ) -> bool:
        """Whether it kept stored."""
        if stored is None or self._changed_since(call):
            return False
        return await self._storage.store(lookup, stored)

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
                lookup = await self._storage.get(call.key, call.tags)
            except BackendError as error:
                self._hooks.on_error(Failure(Operation.GET, call.key, error))
            else:
                answer = self._policy.answer_for(self._entry_format.decode(lookup))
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
        within_if_error, within_if_slow = self._policy.stale_windows(stored)
        has_stale_answer = within_if_error or within_if_slow
        load_and_store = functools.partial(
            self._load_and_store, lookup=lookup, load=load, has_stale_answer=has_stale_answer
        )
        try:
            if within_if_slow:
                loaded = await self._revalidation.wait_at_most_slow_after(call, load_and_store)
            else:
                loaded = await load_and_store(call)
        except Exception as error:
            stale_answer = self._policy.stale_answer(
                stored, error, load_seconds=call.stopwatch.seconds, has_stale_answer=has_stale_answer
            )
            if stale_answer is None:
                raise
            self._hooks.on_error(Failure(Operation.LOAD, call.key, error))
            return stale_answer
        if loaded is None:
            return Answer.of(stored, CacheStatus.STALE_IF_SLOW, call.stopwatch.seconds)
        return loaded


type AsyncLoad[R] = Callable[[], Awaitable[R]]
