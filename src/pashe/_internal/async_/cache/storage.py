from __future__ import annotations

from typing import TYPE_CHECKING, Final, final

from pashe._internal.async_.cache.fallback_store import AsyncFallbackStore
from pashe._internal.async_.cache.tag_counters import AsyncTagCounters
from pashe._internal.cache.call import active_memo
from pashe._internal.cache.entry import Lookup, Place, pack, unpack
from pashe._internal.cache.generations import Validity, validity
from pashe.errors import BackendError, CodecError, ValueTooLargeError
from pashe.hooks import Failure, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
    from pashe._internal.cache.entry import Encoded
    from pashe._internal.cache.generations import Generations
    from pashe._internal.keys import KeyAndTags
    from pashe.hooks import Hook
    from pashe.options import Fallback

_ADD_TRIES: Final = 3  # a write after a dead entry goes; a third try finds a live one or gives up


@final
class AsyncStorage:
    # The entries of a cache: in the backend, each under the generations of its tags, or in the fallback
    # while the backend fails. What a call reads and stores works around a failing backend and tells the
    # hooks; what is read and written by hand raises, unless there is a fallback to answer.
    __slots__ = ("_backend", "_counters", "_fallback", "_hooks", "_invalidations")

    def __init__(
        self,
        backend: AsyncPrefixedBackend,
        *,
        fallback: Fallback[AsyncBackend] | None,
        hooks: Hook,
    ) -> None:
        """``fallback``: under the prefix of the cache, as its backend is; the cache closes it."""
        self._backend = backend
        self._counters = AsyncTagCounters(backend)
        self._fallback = None if fallback is None else AsyncFallbackStore(fallback, hooks=hooks)
        self._hooks = hooks

        self._invalidations = 0

    @property
    def invalidations(self) -> int:
        return self._invalidations

    # On the way of a call

    async def lookup(
        self,
        key: str,
        tags: tuple[str, ...],
        now: float,
    ) -> Lookup:
        try:
            return await self._read(key, tags, now)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.GET, key, error))
            return await self._read_fallback(key, now)

    async def lookup_many(self, keys_and_tags: Sequence[KeyAndTags], now: float) -> list[Lookup]:
        """The entries of a batch and the generations of their tags, in one call to the backend."""
        try:
            return await self._read_many(keys_and_tags, now)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.GET_MANY, "", error))
            return [await self._read_fallback(key, now) for key, _ in keys_and_tags]  # noqa: WPS476 - memory, nothing to win at once

    async def store(self, lookup: Lookup, encoded: Encoded) -> bool:
        """Whether encoded is kept, in the backend or in the fallback."""
        if lookup.place is Place.FALLBACK:
            return await self._store_in_fallback(lookup.key, encoded)
        try:
            await self._backend.set(
                lookup.key, pack(encoded.entry, lookup.tag_generations), ttl=encoded.storage_seconds
            )
        except ValueTooLargeError as error:
            # the backend is up: the fallback would never answer it
            self._hooks.on_error(Failure(Operation.SET, lookup.key, error))
            return False
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.SET, lookup.key, error))
            return await self._store_in_fallback(lookup.key, encoded)
        return True

    async def store_many(self, loaded: Sequence[tuple[Lookup, Encoded]]) -> None:
        in_fallback = {lookup.key: encoded for lookup, encoded in loaded if lookup.place is Place.FALLBACK}
        in_backend = {lookup.key: encoded for lookup, encoded in loaded if lookup.place is Place.BACKEND}
        if in_backend:
            tag_generations = {lookup.key: lookup.tag_generations for lookup, _ in loaded}
            raws = {key: pack(encoded.entry, tag_generations[key]) for key, encoded in in_backend.items()}
            try:
                await self._backend.set_many(raws, ttl=max(encoded.storage_seconds for encoded in in_backend.values()))
            except ValueTooLargeError as error:
                self._hooks.on_error(Failure(Operation.SET_MANY, "", error))
            except BackendError as error:
                self._hooks.on_error(Failure(Operation.SET_MANY, "", error))
                in_fallback.update(in_backend)
        for key, encoded in in_fallback.items():
            await self._store_in_fallback(key, encoded)  # noqa: WPS476 - memory, nothing to win at once

    # By hand: a failing backend raises, as there is no load to answer with, unless the cache has
    # a fallback, which answers and keeps then. add alone needs the backend: one write of one process.

    async def get(
        self,
        key: str,
        tags: tuple[str, ...],
        now: float,
    ) -> Lookup:
        if self._fallback is not None:
            return await self.lookup(key, tags, now)
        return await self._read(key, tags, now)

    async def get_many(self, keys_and_tags: Sequence[KeyAndTags], now: float) -> list[Lookup]:
        if self._fallback is not None:
            return await self.lookup_many(keys_and_tags, now)
        return await self._read_many(keys_and_tags, now)

    async def set(
        self,
        key: str,
        tags: tuple[str, ...],
        encoded: Encoded,
    ) -> None:
        self.forget(key)
        try:
            tag_generations = await self._counters.read(tags)
            await self._backend.set(key, pack(encoded.entry, tag_generations), ttl=encoded.storage_seconds)
        except BackendError as error:
            if self._fallback is None:
                raise
            self._hooks.on_error(Failure(Operation.SET, key, error))
            await self._store_in_fallback(key, encoded)

    async def set_many(self, entries: Mapping[KeyAndTags, Encoded]) -> None:
        """One write of the backend for every key."""
        for written, _ in entries:
            self.forget(written)
        ttl = max(encoded.storage_seconds for encoded in entries.values())
        every_tag = list(dict.fromkeys(tag for _, tags in entries for tag in tags))
        try:
            generations = dict(zip(every_tag, await self._counters.read(every_tag), strict=True))
            await self._backend.set_many(
                {
                    key: pack(encoded.entry, tuple(generations[tag] for tag in tags))
                    for (key, tags), encoded in entries.items()
                },
                ttl=ttl,
            )
        except BackendError as error:
            if self._fallback is None:
                raise
            self._hooks.on_error(Failure(Operation.SET_MANY, "", error))
            for (key, _), encoded in entries.items():
                await self._store_in_fallback(key, encoded)  # noqa: WPS476 - memory, nothing to win at once

    async def add(
        self,
        key: str,
        tags: tuple[str, ...],
        encoded: Encoded,
        *,
        now: float,
        is_live: Callable[[Lookup], bool],
    ) -> bool:
        """Store encoded unless key holds an entry is_live accepts; whether it stored, atomic as SET NX.

        An entry no call would answer with, such as an expired one or one of an old generation of
        a tag, still holds the key in the backend: it is deleted, if it is still the same, and the
        write is tried again.
        """
        tag_generations = await self._counters.read(tags)
        raw = pack(encoded.entry, tag_generations)
        self.forget(key)

        for _ in range(_ADD_TRIES):
            if await self._backend.set_if_absent(key, raw, ttl=encoded.storage_seconds):  # noqa: WPS476 - a write, then one after a dead entry goes
                return True
            held = await self._backend.get(key)  # noqa: WPS476
            if held is not None and is_live(self._lookup(key, held, tag_generations, now=now)):
                return False
            if held is not None:
                await self._backend.delete_if_equals(key, held)  # noqa: WPS476 - as above; another writer may have replaced it
        return False

    async def delete(self, key: str) -> bool:
        self.forget(key)
        return await self._backend.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        for deleted in keys:
            self.forget(deleted)
        return await self._backend.delete_many(keys)

    def forget(self, key: str) -> None:
        """Drop the answer of key a memo block keeps, as it changed."""
        memo = active_memo()
        if memo is not None:
            memo.pop((self, key), None)

    async def invalidate_tags(self, tags: Sequence[str], *, invalidation: Invalidation = Invalidation.HARD) -> None:
        memo = active_memo()
        if memo is not None:
            memo.clear()
        try:
            for tag in tags:
                await self._counters.advance(tag, invalidation)  # noqa: WPS476 - rare: one write after another is fine
        finally:
            # counted after the writes: a load that started meanwhile may have read the old data
            self._invalidations += 1

    def _lookup(
        self,
        key: str,
        raw: bytes | None,
        tag_generations: Generations,
        *,
        now: float,
        place: Place = Place.BACKEND,
    ) -> Lookup:
        """An entry cut short, of another format, or of a tag invalidated after it was stored, is no entry."""
        if raw is None:
            return Lookup(key, None, tag_generations, place)
        try:
            entry, stored_under = unpack(raw)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.DECODE, key, error))
            return Lookup(key, None, tag_generations, place)
        match validity(stored_under, tag_generations):
            case Validity.VALID:
                return Lookup(key, entry, tag_generations, place)
            case Validity.INVALIDATED_SOFTLY:
                # stale from now on
                stale = entry._replace(stale_at=min(entry.stale_at, now))
                return Lookup(key, stale, tag_generations, place)
            case Validity.INVALIDATED:
                return Lookup(key, None, tag_generations, place)

    async def _read(
        self,
        key: str,
        tags: Sequence[str],
        now: float,
    ) -> Lookup:
        raw, *counters = await self._backend.get_many([key, *self._counters.keys(tags)])
        return self._lookup(key, raw, await self._counters.generations(tags, counters), now=now)

    async def _read_many(self, keys_and_tags: Sequence[KeyAndTags], now: float) -> list[Lookup]:
        """The entries, with the counters of all their tags, in one call to the backend."""
        every_tag = list(dict.fromkeys(tag for _, tags in keys_and_tags for tag in tags))
        raws = await self._backend.get_many([*(key for key, _ in keys_and_tags), *self._counters.keys(every_tag)])
        generations = await self._counters.generations(every_tag, raws[len(keys_and_tags) :])
        by_tag = dict(zip(every_tag, generations, strict=True))
        return [
            self._lookup(key, raw, tuple(by_tag[tag] for tag in tags), now=now)
            for (key, tags), raw in zip(keys_and_tags, raws, strict=False)
        ]

    async def _read_fallback(self, key: str, now: float) -> Lookup:
        raw = None if self._fallback is None else await self._fallback.get(key)
        return self._lookup(key, raw, (), now=now, place=Place.FALLBACK)

    async def _store_in_fallback(self, key: str, encoded: Encoded) -> bool:
        return self._fallback is not None and await self._fallback.store(key, encoded)
