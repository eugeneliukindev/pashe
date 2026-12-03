from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import CachedResult
from pashe._internal.cache.entry import OnError, Place

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.cache.answer import Answer
    from pashe._internal.cache.entry_codec import EntryCodec
    from pashe._internal.cache.local_writes_async import AsyncLocalWrites
    from pashe._internal.cache.storage_async import AsyncStorage
    from pashe._internal.keys.entry_key import EntryKey

type _Loaded[R] = tuple[CachedResult[R], R]


@final
class AsyncCallResults[R]:
    # The results of one cached function on the way of a call: what the cache has before a load, and what it
    # stores after one, unless a write by hand came meanwhile.
    __slots__ = ("_entry_codec", "_local_writes", "_storage")

    def __init__(
        self,
        entry_codec: EntryCodec[R],
        *,
        storage: AsyncStorage,
        local_writes: AsyncLocalWrites,
    ) -> None:
        self._entry_codec = entry_codec
        self._storage = storage
        self._local_writes = local_writes

    async def get(self, entry_key: EntryKey, *, on_error: OnError) -> CachedResult[R]:
        # before the read: a write that comes during it is seen too
        last_write = self._local_writes.get_last_write(entry_key.key)
        stored = await self._storage.get(entry_key, on_error=on_error)
        answer, stale = self._entry_codec.decode(stored)
        return CachedResult(answer=answer, stale=stale, stored=stored, last_write=last_write)

    async def get_stored(self, entry_key: EntryKey) -> CachedResult[R]:
        """Nothing, whatever is stored, which is not decoded: for a load whose result takes its place."""
        last_write = self._local_writes.get_last_write(entry_key.key)
        stored = await self._storage.get(entry_key, on_error=OnError.IGNORE)
        return CachedResult(answer=None, stale=None, stored=stored, last_write=last_write)

    async def get_many(self, entry_keys: Sequence[EntryKey], *, on_error: OnError) -> list[CachedResult[R]]:
        """As get for each, in one read of the backend."""
        last_writes = [self._local_writes.get_last_write(entry_key.key) for entry_key in entry_keys]
        stored = await self._storage.get_many(entry_keys, on_error=on_error)

        cached: list[CachedResult[R]] = []
        for one, last_write in zip(stored, last_writes, strict=True):
            answer, stale = self._entry_codec.decode(one)
            cached.append(CachedResult(answer=answer, stale=stale, stored=one, last_write=last_write))

        return cached

    async def get_many_stored(self, entry_keys: Sequence[EntryKey]) -> list[CachedResult[R]]:
        last_writes = [self._local_writes.get_last_write(entry_key.key) for entry_key in entry_keys]
        stored = await self._storage.get_many(entry_keys, on_error=OnError.IGNORE)

        return [
            CachedResult(answer=None, stale=None, stored=one, last_write=last_write)
            for one, last_write in zip(stored, last_writes, strict=True)
        ]

    async def set_loaded(
        self,
        cached: CachedResult[R],
        result: R,
        *,
        load_seconds: float,
    ) -> Answer[R]:
        """Store what a load after cached returned, unless a write by hand came since; the answer it makes."""
        new = None
        if self._is_current(cached):
            new = self._entry_codec.encode_loaded(result, entry_key=cached.stored.entry_key, load_seconds=load_seconds)
        if new is not None and not await self._storage.set_loaded(cached.stored, new):
            new = None

        return self._entry_codec.answer_loaded(result, new, load_seconds=load_seconds)

    async def set_refreshed(
        self,
        cached: CachedResult[R],
        result: R,
        *,
        load_seconds: float,
    ) -> None:
        """Store a loaded result in place of the stored one, as set; one the policy refuses deletes it."""
        self._local_writes.delete_remembered([cached.stored.entry_key.key])
        if not self._is_current(cached):
            return

        new = self._entry_codec.encode_loaded(result, entry_key=cached.stored.entry_key, load_seconds=load_seconds)
        if new is not None:
            await self._storage.set_loaded(cached.stored, new)
        elif cached.stored.place is Place.BACKEND:
            await self._storage.delete(cached.stored.entry_key.key)

    async def set_not_found(self, cached: CachedResult[R]) -> None:
        """Store that a load after cached found nothing, as set, if NotFound stores it."""
        new = self._entry_codec.encode_not_found() if self._is_current(cached) else None
        if new is not None:
            await self._storage.set_loaded(cached.stored, new)

    async def set_many_loaded(
        self,
        loaded: Sequence[_Loaded[R]],
        *,
        load_seconds: float,
    ) -> list[Answer[R]]:
        """As set for each, in one write of the backend: what was cached is of one read."""
        new = [
            self._entry_codec.encode_loaded(result, entry_key=cached.stored.entry_key, load_seconds=load_seconds)
            if self._is_current(cached)
            else None
            for cached, result in loaded
        ]
        to_set = [(cached.stored, entry) for (cached, _), entry in zip(loaded, new, strict=True) if entry is not None]
        is_set = iter(await self._storage.set_many_loaded(to_set))

        return [
            self._entry_codec.answer_loaded(
                result, entry if entry is not None and next(is_set) else None, load_seconds=load_seconds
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
        self._local_writes.delete_remembered(
            cached.stored.entry_key.key for cached in (*(one for one, _ in loaded), *left_out)
        )

        new = [
            (
                cached,
                self._entry_codec.encode_loaded(result, entry_key=cached.stored.entry_key, load_seconds=load_seconds),
            )
            for cached, result in loaded
            if self._is_current(cached)
        ]
        await self._storage.set_many_loaded([(cached.stored, entry) for cached, entry in new if entry is not None])

        refused = [
            *(cached for cached, entry in new if entry is None),
            *(cached for cached in left_out if self._is_current(cached)),
        ]
        to_delete = [cached.stored.entry_key.key for cached in refused if cached.stored.place is Place.BACKEND]
        if to_delete:
            await self._storage.delete_many(to_delete)

    def _is_current(self, cached: CachedResult[R]) -> bool:
        """Whether no write by hand came since cached was read: what a load after it returned is old otherwise."""
        return cached.last_write is self._local_writes.get_last_write(cached.stored.entry_key.key)
