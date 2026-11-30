from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Answer, CachedResult
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from pashe._internal.async_.cache.changes import AsyncChanges
    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.entry_format import EntryFormat
    from pashe._internal.keys.function import EntryKey

type _Loaded[R] = tuple[CachedResult[R], R]


@final
class AsyncCachedResults[R]:
    # The results of one cached function on the way of a call: what the cache has before a load, and what it
    # stores after one, unless a write by hand came meanwhile.
    __slots__ = ("_clock", "_format", "_storage", "changes")

    def __init__(
        self,
        entry_format: EntryFormat[R],
        *,
        storage: AsyncStorage,
        changes: AsyncChanges,
        clock: Callable[[], float],
    ) -> None:
        self._format = entry_format
        self._storage = storage
        self.changes = changes
        self._clock = clock

    async def get(self, entry_key: EntryKey, *, on_error: OnError) -> CachedResult[R]:
        # before the read: a write that comes during it is seen too
        last_write = self.changes.get_last_write(entry_key.key)
        now = self._clock()
        return self._format.decode(await self._storage.get(entry_key, now, on_error=on_error), last_write, now=now)

    async def get_uncached(self, entry_key: EntryKey) -> CachedResult[R]:
        """Nothing, whatever is stored, which is not decoded: for a load whose result takes its place."""
        last_write = self.changes.get_last_write(entry_key.key)
        stored = await self._storage.get(entry_key, self._clock(), on_error=OnError.IGNORE)
        return CachedResult(None, None, stored, last_write)

    async def get_many(self, entry_keys: Sequence[EntryKey], *, on_error: OnError) -> list[CachedResult[R]]:
        """As get for each, in one read of the backend; nothing inside no_cache."""
        if in_no_cache():
            return await self.get_many_uncached(entry_keys)
        last_writes = [self.changes.get_last_write(entry_key.key) for entry_key in entry_keys]
        now = self._clock()
        stored = await self._storage.get_many(entry_keys, now, on_error=on_error)
        return [
            self._format.decode(one, last_write, now=now) for one, last_write in zip(stored, last_writes, strict=True)
        ]

    async def get_many_uncached(self, entry_keys: Sequence[EntryKey]) -> list[CachedResult[R]]:
        last_writes = [self.changes.get_last_write(entry_key.key) for entry_key in entry_keys]
        stored = await self._storage.get_many(entry_keys, self._clock(), on_error=OnError.IGNORE)
        return [CachedResult(None, None, one, last_write) for one, last_write in zip(stored, last_writes, strict=True)]

    async def set(
        self,
        cached: CachedResult[R],
        result: R,
        *,
        load_seconds: float,
    ) -> Answer[R]:
        """Store what a load after cached returned, unless a write by hand came since; the answer it makes."""
        now = self._clock()
        new = None
        if self._is_current(cached):
            new = self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=now)
        stored = new is not None and await self._storage.set_loaded(cached.stored, new)
        stale_at = new.entry.stale_at if stored and new is not None else None
        return Answer(result, CacheStatus.MISS, now, load_seconds, stale_at)

    async def set_refreshed(
        self,
        cached: CachedResult[R],
        result: R,
        *,
        load_seconds: float,
    ) -> None:
        """Store a loaded result in place of the stored one, as set; one the policy refuses deletes it."""
        self.changes.delete_remembered([cached.stored.key])
        if not self._is_current(cached):
            return
        new = self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=self._clock())
        if new is not None:
            await self._storage.set_loaded(cached.stored, new)
        elif not cached.stored.from_fallback:
            await self._storage.delete(cached.stored.key)

    async def set_not_found(self, cached: CachedResult[R]) -> None:
        """Keep that a load after cached found nothing, as set, if Negative keeps it."""
        new = self._format.encode_not_found(now=self._clock()) if self._is_current(cached) else None
        if new is not None:
            await self._storage.set_loaded(cached.stored, new)

    async def set_many(
        self,
        loaded: Sequence[_Loaded[R]],
        *,
        load_seconds: float,
    ) -> list[Answer[R]]:
        """As set for each, in one write of the backend: what was cached is of one read."""
        now = self._clock()
        new = [
            self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=now)
            if self._is_current(cached)
            else None
            for cached, result in loaded
        ]
        to_set = [(cached.stored, entry) for (cached, _), entry in zip(loaded, new, strict=True) if entry is not None]
        is_set = iter(await self._storage.set_many_loaded(to_set))
        return [
            Answer(
                result,
                CacheStatus.MISS,
                now,
                load_seconds,
                entry.entry.stale_at if entry is not None and next(is_set) else None,
            )
            for (_, result), entry in zip(loaded, new, strict=True)
        ]

    async def set_many_refreshed(
        self,
        loaded: Sequence[_Loaded[R]],
        left_out: Sequence[CachedResult[R]],
        *,
        load_seconds: float,
    ) -> None:
        """As set_refreshed for each, in one write of the backend; what the load left out is deleted too."""
        self.changes.delete_remembered(cached.stored.key for cached in (*(one for one, _ in loaded), *left_out))
        now = self._clock()
        new = [
            (cached, self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=now))
            for cached, result in loaded
            if self._is_current(cached)
        ]
        await self._storage.set_many_loaded([(cached.stored, entry) for cached, entry in new if entry is not None])
        refused = [
            *(cached for cached, entry in new if entry is None),
            *(cached for cached in left_out if self._is_current(cached)),
        ]
        to_delete = [cached.stored.key for cached in refused if not cached.stored.from_fallback]
        if to_delete:
            await self._storage.delete_many(to_delete)

    def _is_current(self, cached: CachedResult[R]) -> bool:
        """Whether no write by hand came since cached was read: what a load after it returned is old otherwise."""
        return cached.last_write is self.changes.get_last_write(cached.stored.key)
