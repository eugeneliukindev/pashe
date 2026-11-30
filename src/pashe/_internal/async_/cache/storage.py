from __future__ import annotations

from typing import TYPE_CHECKING, Final, final

from pashe._internal.async_.cache.fallback_storage import AsyncFallbackStorage
from pashe._internal.async_.cache.tag_versions import AsyncTagVersions
from pashe._internal.cache.context import clear_memo
from pashe._internal.cache.entry import Entry, NewEntry, OnError, StoredEntry
from pashe._internal.cache.tag_versions import Validity, Versions, validity
from pashe.errors import BackendError, CodecError, ValueTooLargeError
from pashe.hooks import Failure, Hook, Operation

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
    from pashe._internal.keys.function import EntryKey
    from pashe.options import Fallback, Invalidation

_ADD_TRIES: Final = 3  # a write after a dead entry goes; a third try finds a live one or gives up


@final
class AsyncStorage:
    # The entries of a cache: in the backend, each under the versions of its tags, or in the fallback
    # while the backend fails. add, delete and invalidate_tags need the backend: no fallback stands for them.
    __slots__ = ("_backend", "_fallback", "_hooks", "_tag_versions", "invalidations")

    def __init__(
        self,
        backend: AsyncPrefixedBackend,
        *,
        fallback: Fallback[AsyncBackend] | None,
        hooks: Hook,
    ) -> None:
        """``fallback``: under the prefix of the cache, as its backend is; the cache closes it."""
        self._backend = backend
        self._tag_versions = AsyncTagVersions(backend)
        self._fallback = None if fallback is None else AsyncFallbackStorage(fallback, hooks=hooks)
        self._hooks = hooks

        # in this process
        self.invalidations = 0

    async def get(
        self,
        entry_key: EntryKey,
        now: float,
        *,
        on_error: OnError,
    ) -> StoredEntry:
        key, tags = entry_key.key, entry_key.tags
        try:
            raw, *raw_versions = await self._backend.get_many([key, *self._tag_versions.keys(tags)])
            tag_versions = await self._tag_versions.parse(tags, raw_versions)
        except BackendError as error:
            self._raise_or_report(Failure(Operation.GET, key, error), on_error)
            return await self._get_from_fallback(key, now)
        return self._parse(key, raw, tag_versions, now=now)

    async def get_many(
        self,
        entry_keys: Sequence[EntryKey],
        now: float,
        *,
        on_error: OnError,
    ) -> list[StoredEntry]:
        """As get for each, in one call to the backend."""
        every_tag = list(dict.fromkeys(tag for entry_key in entry_keys for tag in entry_key.tags))
        try:
            raws = await self._backend.get_many(
                [*(entry_key.key for entry_key in entry_keys), *self._tag_versions.keys(every_tag)]
            )
            tag_versions = await self._tag_versions.parse(every_tag, raws[len(entry_keys) :])
        except BackendError as error:
            self._raise_or_report(Failure(Operation.GET_MANY, "", error), on_error)
            return [await self._get_from_fallback(entry_key.key, now) for entry_key in entry_keys]  # noqa: WPS476 - a local backend, nothing to win at once
        by_tag = dict(zip(every_tag, tag_versions, strict=True))
        return [
            self._parse(entry_key.key, raw, tuple(by_tag[tag] for tag in entry_key.tags), now=now)
            for entry_key, raw in zip(entry_keys, raws, strict=False)
        ]

    async def set(self, entry_key: EntryKey, new: NewEntry) -> None:
        """Store an entry given by hand, under the versions of now; a failing backend with no fallback raises."""
        key, tags = entry_key.key, entry_key.tags
        try:
            tag_versions = await self._tag_versions.get(tags)
            await self._backend.set(key, new.entry.to_bytes(tag_versions), ttl=new.storage_seconds)
        except (BackendError, ValueTooLargeError) as error:
            await self._set_in_fallback([(key, new)], Failure(Operation.SET, key, error), OnError.RAISE)

    async def set_loaded(self, stored: StoredEntry, new: NewEntry) -> bool:
        """Store what a load after stored was read returned, under the versions of that read; whether it is stored."""
        key = stored.key
        if stored.from_fallback:
            return self._fallback is not None and await self._fallback.set(key, new)
        try:
            await self._backend.set(key, new.entry.to_bytes(stored.tag_versions), ttl=new.storage_seconds)
        except (BackendError, ValueTooLargeError) as error:
            is_set = await self._set_in_fallback([(key, new)], Failure(Operation.SET, key, error), OnError.IGNORE)
            return is_set[0]
        return True

    async def set_many(self, new_entries: Mapping[EntryKey, NewEntry]) -> None:
        """As set for each, in one write of the backend."""
        every_tag = list(dict.fromkeys(tag for entry_key in new_entries for tag in entry_key.tags))
        try:
            by_tag = dict(zip(every_tag, await self._tag_versions.get(every_tag), strict=True))
            await self._backend.set_many(
                {
                    entry_key.key: new.entry.to_bytes(tuple(by_tag[tag] for tag in entry_key.tags))
                    for entry_key, new in new_entries.items()
                },
                ttl=max(new.storage_seconds for new in new_entries.values()),
            )
        except (BackendError, ValueTooLargeError) as error:
            by_key = [(entry_key.key, new) for entry_key, new in new_entries.items()]
            await self._set_in_fallback(by_key, Failure(Operation.SET_MANY, "", error), OnError.RAISE)

    async def set_many_loaded(self, loaded: Sequence[tuple[StoredEntry, NewEntry]]) -> list[bool]:
        """As set_loaded for each, in one write of the backend: what was stored is of one read, so of one place."""
        if not loaded:
            return []
        by_key = [(stored.key, new) for stored, new in loaded]
        if loaded[0][0].from_fallback:
            return await self._set_in_fallback(by_key)
        raws = {stored.key: new.entry.to_bytes(stored.tag_versions) for stored, new in loaded}
        try:
            await self._backend.set_many(raws, ttl=max(new.storage_seconds for _, new in loaded))
        except (BackendError, ValueTooLargeError) as error:
            return await self._set_in_fallback(by_key, Failure(Operation.SET_MANY, "", error), OnError.IGNORE)
        return [True for _ in loaded]

    async def add(
        self,
        entry_key: EntryKey,
        new: NewEntry,
        *,
        now: float,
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
            if await self._backend.add(key, raw, ttl=new.storage_seconds):  # noqa: WPS476 - a write, then one after a dead entry goes
                return True
            held = await self._backend.get(key)  # noqa: WPS476
            if held is not None and is_live(self._parse(key, held, tag_versions, now=now)):
                return False
            if held is not None:
                await self._backend.delete_if_equals(key, held)  # noqa: WPS476 - as above; another writer may have replaced it
        return False

    async def delete(self, key: str) -> bool:
        return await self._backend.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        return await self._backend.delete_many(keys)

    async def invalidate_tags(self, tags: Sequence[str], invalidation: Invalidation) -> None:
        # names no keys: whatever a memo block keeps may be of one of the tags
        clear_memo()
        try:
            for tag in tags:
                await self._tag_versions.invalidate(tag, invalidation)  # noqa: WPS476 - rare: one write after another is fine
        finally:
            # counted after the writes: a load that started meanwhile may have read the old data
            self.invalidations += 1

    def _raise_or_report(self, failure: Failure, on_error: OnError) -> None:
        """Raise the error of failure, unless a load or the fallback stands for the backend: then the hooks hear of it."""
        if on_error is OnError.RAISE and self._fallback is None:
            raise failure.error
        self._hooks.on_error(failure)

    async def _get_from_fallback(self, key: str, now: float) -> StoredEntry:
        raw = None if self._fallback is None else await self._fallback.get(key)
        return self._parse(key, raw, (), now=now, from_fallback=True)

    def _parse(
        self,
        key: str,
        raw: bytes | None,
        tag_versions: Versions,
        *,
        now: float,
        from_fallback: bool = False,
    ) -> StoredEntry:
        """An entry cut short, of another format, or of a tag invalidated after it was stored, is no entry."""
        if raw is None:
            return StoredEntry(key, None, tag_versions, from_fallback)
        try:
            entry, stored_under = Entry.from_bytes(raw)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.DECODE, key, error))
            return StoredEntry(key, None, tag_versions, from_fallback)
        match validity(stored_under, tag_versions):
            case Validity.VALID:
                return StoredEntry(key, entry, tag_versions, from_fallback)
            case Validity.INVALIDATED_SOFTLY:
                # stale from now on
                stale = entry._replace(stale_at=min(entry.stale_at, now))
                return StoredEntry(key, stale, tag_versions, from_fallback)
            case Validity.INVALIDATED:
                return StoredEntry(key, None, tag_versions, from_fallback)

    async def _set_in_fallback(
        self,
        by_key: Sequence[tuple[str, NewEntry]],
        failure: Failure | None = None,
        on_error: OnError = OnError.IGNORE,
    ) -> list[bool]:
        """Store entries while the backend fails; whether each is. ``failure``: of the write that just did."""
        if failure is not None and isinstance(failure.error, ValueTooLargeError):
            # the backend is up: the fallback would never answer it
            if on_error is OnError.RAISE:
                raise failure.error
            self._hooks.on_error(failure)
            return [False for _ in by_key]
        if failure is not None:
            self._raise_or_report(failure, on_error)
        if self._fallback is None:
            return [False for _ in by_key]
        return [await self._fallback.set(key, new) for key, new in by_key]  # noqa: WPS476 - a local backend, nothing to win at once
