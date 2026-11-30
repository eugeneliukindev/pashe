from __future__ import annotations

from typing import TYPE_CHECKING, Final, final

from pashe._internal.async_.cache.fallback_store import AsyncFallbackStore
from pashe._internal.async_.cache.tag_counters import AsyncTagCounters
from pashe._internal.cache.call import active_memo
from pashe._internal.cache.entry import Encoded, Lookup, OnOutage, Place, pack, unpack
from pashe._internal.cache.generations import Generations, Validity, validity
from pashe.errors import BackendError, CodecError, ValueTooLargeError
from pashe.hooks import Failure, Hook, Operation
from pashe.options import Fallback, Invalidation

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
    from pashe._internal.keys import KeyAndTags

_ADD_TRIES: Final = 3  # a write after a dead entry goes; a third try finds a live one or gives up


@final
class AsyncStorage:
    # The entries of a cache: in the backend, each under the generations of its tags, or in the fallback
    # while the backend fails. add, delete and invalidate_tags need the backend: no fallback stands for them.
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

    async def read(
        self,
        key: str,
        tags: tuple[str, ...],
        now: float,
        *,
        on_outage: OnOutage,
    ) -> Lookup:
        try:
            raw, *counters = await self._backend.get_many([key, *self._counters.keys(tags)])
            generations = await self._counters.generations(tags, counters)
        except BackendError as error:
            self._work_around(Failure(Operation.GET, key, error), on_outage)
            return await self._read_fallback(key, now)
        return self._lookup(key, raw, generations, now=now)

    async def read_many(
        self,
        keys_and_tags: Sequence[KeyAndTags],
        now: float,
        *,
        on_outage: OnOutage,
    ) -> list[Lookup]:
        """As read for each, in one call to the backend."""
        every_tag = list(dict.fromkeys(tag for _, tags in keys_and_tags for tag in tags))
        try:
            raws = await self._backend.get_many([*(key for key, _ in keys_and_tags), *self._counters.keys(every_tag)])
            generations = await self._counters.generations(every_tag, raws[len(keys_and_tags) :])
        except BackendError as error:
            self._work_around(Failure(Operation.GET_MANY, "", error), on_outage)
            return [await self._read_fallback(key, now) for key, _ in keys_and_tags]  # noqa: WPS476 - memory, nothing to win at once
        by_tag = dict(zip(every_tag, generations, strict=True))
        return [
            self._lookup(key, raw, tuple(by_tag[tag] for tag in tags), now=now)
            for (key, tags), raw in zip(keys_and_tags, raws, strict=False)
        ]

    async def write(self, lookup: Lookup, encoded: Encoded) -> bool:
        """Store what a load after the read of lookup returned, under the generations of that read; whether it is kept."""
        key = lookup.key
        if lookup.place is Place.FALLBACK:
            return await self._store_in_fallback(key, encoded)
        try:
            await self._backend.set(key, pack(encoded.entry, lookup.tag_generations), ttl=encoded.storage_seconds)
        except (BackendError, ValueTooLargeError) as error:
            kept = await self._rescue([(key, encoded)], Failure(Operation.SET, key, error), OnOutage.WORK_AROUND)
            return kept[0]
        return True

    async def write_many(self, loaded: Sequence[tuple[Lookup, Encoded]]) -> list[bool]:
        """As write for each, in one write of the backend: the lookups are of one read, so of one place."""
        entries = [(lookup.key, encoded) for lookup, encoded in loaded]
        if not loaded or loaded[0][0].place is Place.FALLBACK:
            return [await self._store_in_fallback(key, encoded) for key, encoded in entries]  # noqa: WPS476 - memory, nothing to win at once
        raws = {lookup.key: pack(encoded.entry, lookup.tag_generations) for lookup, encoded in loaded}
        try:
            await self._backend.set_many(raws, ttl=_longest(entries))
        except (BackendError, ValueTooLargeError) as error:
            return await self._rescue(entries, Failure(Operation.SET_MANY, "", error), OnOutage.WORK_AROUND)
        return [True for _ in entries]

    async def put(
        self,
        key: str,
        tags: tuple[str, ...],
        encoded: Encoded,
    ) -> None:
        """Store an entry given by hand, under the generations of now; a failing backend with no fallback raises."""
        self.forget(key)
        try:
            tag_generations = await self._counters.read(tags)
            await self._backend.set(key, pack(encoded.entry, tag_generations), ttl=encoded.storage_seconds)
        except (BackendError, ValueTooLargeError) as error:
            await self._rescue([(key, encoded)], Failure(Operation.SET, key, error), OnOutage.RAISE)

    async def put_many(self, by_key_and_tags: Mapping[KeyAndTags, Encoded]) -> None:
        """As put for each, in one write of the backend."""
        entries = [(key, encoded) for (key, _), encoded in by_key_and_tags.items()]
        for written, _ in entries:
            self.forget(written)
        every_tag = list(dict.fromkeys(tag for _, tags in by_key_and_tags for tag in tags))
        try:
            by_tag = dict(zip(every_tag, await self._counters.read(every_tag), strict=True))
            await self._backend.set_many(
                {
                    key: pack(encoded.entry, tuple(by_tag[tag] for tag in tags))
                    for (key, tags), encoded in by_key_and_tags.items()
                },
                ttl=_longest(entries),
            )
        except (BackendError, ValueTooLargeError) as error:
            await self._rescue(entries, Failure(Operation.SET_MANY, "", error), OnOutage.RAISE)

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

    async def _rescue(
        self,
        entries: Sequence[tuple[str, Encoded]],
        failure: Failure,
        on_outage: OnOutage,
    ) -> list[bool]:
        """Keep in the fallback the entries a failed write did not; whether each is kept."""
        if isinstance(failure.error, ValueTooLargeError):
            # the backend is up: the fallback would never answer it
            if on_outage is OnOutage.RAISE:
                raise failure.error
            self._hooks.on_error(failure)
            return [False for _ in entries]
        self._work_around(failure, on_outage)
        return [await self._store_in_fallback(key, encoded) for key, encoded in entries]  # noqa: WPS476 - memory, nothing to win at once

    async def _store_in_fallback(self, key: str, encoded: Encoded) -> bool:
        return self._fallback is not None and await self._fallback.store(key, encoded)

    def _work_around(self, failure: Failure, on_outage: OnOutage) -> None:
        """Raise the error of failure, unless a load or the fallback stands for the backend: then the hooks hear of it."""
        if on_outage is OnOutage.RAISE and self._fallback is None:
            raise failure.error
        self._hooks.on_error(failure)

    async def _read_fallback(self, key: str, now: float) -> Lookup:
        raw = None if self._fallback is None else await self._fallback.get(key)
        return self._lookup(key, raw, (), now=now, place=Place.FALLBACK)


def _longest(entries: Sequence[tuple[str, Encoded]]) -> float:
    return max(encoded.storage_seconds for _, encoded in entries)
