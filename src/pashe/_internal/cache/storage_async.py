from __future__ import annotations

from typing import TYPE_CHECKING, Final, final

from pashe._internal.cache.entry import Entry, NewEntry, OnError, Place, StoredEntry
from pashe._internal.cache.fallback_storage_async import AsyncFallbackStorage, AsyncNoOpFallbackStorage
from pashe._internal.cache.tag_versions_async import AsyncTagVersions
from pashe._internal.cache.tag_versions_base import stale_since
from pashe.errors import BackendError, EntryError, EntryTooLargeError
from pashe.hooks import ErrorEvent, Hook, Operation

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe._internal.backends.backend_async import AsyncBackend
    from pashe._internal.backends.keyspace_async import AsyncKeyspaceBackend
    from pashe._internal.keys.entry_key import EntryKey
    from pashe.options import Fallback, Invalidation

_ADD_TRIES: Final = 3  # a write after a dead entry goes; a third try finds a live one or gives up


@final
class AsyncStorage:
    # The entries of a cache: in the backend, each under the versions of its tags, or in the fallback
    # while the backend fails. add, delete and invalidate_tags need the backend: no fallback stands for them.
    __slots__ = ("_backend", "_fallback", "_hooks", "_tag_versions")

    def __init__(
        self,
        backend: AsyncKeyspaceBackend,
        *,
        fallback: Fallback[AsyncBackend] | None,
        hooks: Hook,
    ) -> None:
        """``fallback``: under the prefix of the cache, as its backend is."""
        self._backend = backend
        self._hooks = hooks

        self._tag_versions = AsyncTagVersions(backend)
        self._fallback = (
            AsyncNoOpFallbackStorage(hooks=hooks) if fallback is None else AsyncFallbackStorage(fallback, hooks=hooks)
        )

    async def get(self, entry_key: EntryKey, *, on_error: OnError) -> StoredEntry:
        key, tags = entry_key.key, entry_key.tags
        try:
            raw, *raw_versions = await self._backend.get_many([key, *self._tag_versions.keys(tags)])
            tag_versions = await self._tag_versions.versions(tags, raw_versions)
        except BackendError as error:
            raws = await self._fallback.stand_in([key], ErrorEvent(Operation.GET, key, error), on_error)
            return self._stored_entry(entry_key, raws[0], [], place=Place.FALLBACK)
        except EntryTooLargeError as error:
            self._hooks.on_error(ErrorEvent(Operation.GET, key, error))
            return self._stored_entry(entry_key, None, [], place=Place.NOWHERE)

        return self._stored_entry(entry_key, raw, tag_versions)

    async def get_many(self, entry_keys: Sequence[EntryKey], *, on_error: OnError) -> list[StoredEntry]:
        """As get for each, in one call to the backend."""
        every_tag = list(dict.fromkeys(tag for entry_key in entry_keys for tag in entry_key.tags))
        try:
            raws = await self._backend.get_many(
                [*(entry_key.key for entry_key in entry_keys), *self._tag_versions.keys(every_tag)]
            )
            tag_versions = await self._tag_versions.versions(every_tag, raws[len(entry_keys) :])
        except BackendError as error:
            keys = [entry_key.key for entry_key in entry_keys]
            raws = await self._fallback.stand_in(keys, ErrorEvent(Operation.GET_MANY, "", error), on_error)
            return [
                self._stored_entry(entry_key, raw, [], place=Place.FALLBACK)
                for entry_key, raw in zip(entry_keys, raws, strict=True)
            ]
        except EntryTooLargeError as error:
            self._hooks.on_error(ErrorEvent(Operation.GET_MANY, "", error))
            return [self._stored_entry(entry_key, None, [], place=Place.NOWHERE) for entry_key in entry_keys]

        by_tag = dict(zip(every_tag, tag_versions, strict=True))
        return [
            self._stored_entry(entry_key, raw, [by_tag[tag] for tag in entry_key.tags])
            for entry_key, raw in zip(entry_keys, raws, strict=False)
        ]

    async def set(self, entry_key: EntryKey, new: NewEntry) -> None:
        """Store an entry given by hand, under the versions of now; a failing backend with no fallback raises."""
        key, tags = entry_key.key, entry_key.tags
        try:
            tag_versions = await self._tag_versions.get(tags)
            await self._backend.set(key, new.entry.to_bytes(tag_versions), ttl=new.lifetime_seconds)
        except (BackendError, EntryTooLargeError) as error:
            await self._set_in_fallback([(key, new)], ErrorEvent(Operation.SET, key, error), OnError.RAISE)

    async def set_loaded(self, stored: StoredEntry, new: NewEntry) -> bool:
        """Store what a load after stored was read returned, under the versions of that read; whether it is stored."""
        key = stored.entry_key.key
        if stored.place is Place.NOWHERE:
            return False
        if stored.place is Place.FALLBACK:
            kept = await self._fallback.set_many([(key, new)])
            return kept[0]

        try:
            await self._backend.set(key, new.entry.to_bytes(stored.tag_versions), ttl=new.lifetime_seconds)
        except (BackendError, EntryTooLargeError) as error:
            is_set = await self._set_in_fallback([(key, new)], ErrorEvent(Operation.SET, key, error), OnError.IGNORE)
            return is_set[0]

        return True

    async def set_many(self, new_entries: Mapping[EntryKey, NewEntry]) -> None:
        """As set for each, in one write of the backend."""
        every_tag = list(dict.fromkeys(tag for entry_key in new_entries for tag in entry_key.tags))
        try:
            by_tag = dict(zip(every_tag, await self._tag_versions.get(every_tag), strict=True))
            await self._backend.set_many(
                {
                    entry_key.key: new.entry.to_bytes([by_tag[tag] for tag in entry_key.tags])
                    for entry_key, new in new_entries.items()
                },
                ttl=max(new.lifetime_seconds for new in new_entries.values()),
            )
        except (BackendError, EntryTooLargeError) as error:
            by_key = [(entry_key.key, new) for entry_key, new in new_entries.items()]
            await self._set_in_fallback(by_key, ErrorEvent(Operation.SET_MANY, "", error), OnError.RAISE)

    async def set_many_loaded(self, loaded: Sequence[tuple[StoredEntry, NewEntry]]) -> list[bool]:
        """As set_loaded for each, in one write of the backend: what was stored is of one read, so of one place."""
        if not loaded:
            return []
        if loaded[0][0].place is Place.NOWHERE:
            return [False for _ in loaded]

        by_key = [(stored.entry_key.key, new) for stored, new in loaded]
        if loaded[0][0].place is Place.FALLBACK:
            return await self._set_in_fallback(by_key)

        raws = {stored.entry_key.key: new.entry.to_bytes(stored.tag_versions) for stored, new in loaded}
        try:
            await self._backend.set_many(raws, ttl=max(new.lifetime_seconds for _, new in loaded))
        except (BackendError, EntryTooLargeError) as error:
            return await self._set_in_fallback(by_key, ErrorEvent(Operation.SET_MANY, "", error), OnError.IGNORE)

        return [True for _ in loaded]

    async def add(
        self,
        entry_key: EntryKey,
        new: NewEntry,
        *,
        is_live: Callable[[StoredEntry], bool],
    ) -> bool:
        """Store new unless key holds an entry is_live accepts; whether it stored, atomic as SET NX.

        An entry no call would answer with, such as an expired one or one of an old version of a
        tag, still holds the key in the backend: it is deleted, if it is still the same, and the
        write is tried again.
        """
        key, tags = entry_key.key, entry_key.tags
        tag_versions = await self._tag_versions.get(tags)
        raw = new.entry.to_bytes(tag_versions)

        for _ in range(_ADD_TRIES):
            if await self._backend.add(key, raw, ttl=new.lifetime_seconds):  # noqa: WPS476 - a write, then one after a dead entry goes
                return True
            held = await self._backend.get(key)  # noqa: WPS476
            if held is not None and is_live(self._stored_entry(entry_key, held, tag_versions)):
                return False
            if held is not None:
                await self._backend.delete_if_equals(key, held)  # noqa: WPS476 - as above; another writer may have replaced it
        return False

    async def delete(self, key: str) -> bool:
        return await self._backend.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        return await self._backend.delete_many(keys)

    async def invalidate_tags(self, tags: Sequence[str], mode: Invalidation, now: float) -> None:
        await self._tag_versions.invalidate(tags, mode, now)

    def _stored_entry(
        self,
        entry_key: EntryKey,
        raw: bytes | None,
        tag_versions: Sequence[bytes],
        *,
        place: Place = Place.BACKEND,
    ) -> StoredEntry:
        """An entry cut short, of another format, or of a tag invalidated after it was stored, is no entry.

        One of a tag invalidated softly is stale from the moment of the invalidation.
        """
        entry = None
        if raw is not None:
            try:
                read, stored_tag_versions = Entry.from_bytes(raw)
            except EntryError as error:
                self._hooks.on_error(ErrorEvent(Operation.DECODE, entry_key.key, error))
            else:
                since = stale_since(stored_tag_versions, tag_versions)
                if since is not None:
                    read.stale_at = min(read.stale_at, since)
                    entry = read

        return StoredEntry(entry_key=entry_key, entry=entry, tag_versions=tag_versions, place=place)

    async def _set_in_fallback(
        self,
        by_key: Sequence[tuple[str, NewEntry]],
        error_event: ErrorEvent | None = None,
        on_error: OnError = OnError.IGNORE,
    ) -> list[bool]:
        """Store entries while the backend fails; whether each is. ``error_event``: of the write that just did.

        A write by hand raises it, unless the fallback kept every entry: whoever wrote has to know it was not.
        """
        if error_event is not None and isinstance(error_event.error, EntryTooLargeError):
            # the backend is up: the fallback would never answer it
            if on_error is OnError.RAISE:
                raise error_event.error
            self._hooks.on_error(error_event)
            return [False for _ in by_key]

        kept = await self._fallback.set_many(by_key)
        if error_event is None:
            return kept

        if on_error is OnError.RAISE and not all(kept):
            raise error_event.error
        self._hooks.on_error(error_event)
        return kept
