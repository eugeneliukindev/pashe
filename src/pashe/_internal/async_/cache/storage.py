from __future__ import annotations

import random
from typing import TYPE_CHECKING, Final, final

from pashe._internal.cache.call import active_memo
from pashe._internal.cache.entry import Lookup, Place, pack, unpack
from pashe._internal.keys import KeyPrefix
from pashe.errors import BackendError, CodecError, ValueTooLargeError, WrongTypeError
from pashe.hooks import Failure, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
    from pashe._internal.cache.entry import Generations, Stored
    from pashe._internal.keys import KeyAndTags
    from pashe.hooks import Hook
    from pashe.options import Fallback

_ADD_TRIES: Final = 3  # a write after a dead entry goes; a third try finds a live one or gives up
_GENERATION_BITS: Final = 62  # leaves room for a counter to count up within 64 bits
# A generation counts soft invalidations in its low bits and hard ones above them: an entry whose
# generations differ in the low bits alone was invalidated softly.
_SOFT_BITS: Final = 32


@final
class AsyncStorage:
    # Where the entries of a cache live, with the counters of their tags: in the backend, an entry
    # checked against the generations of its tags, or in the fallback, untagged, while the backend
    # fails; a cache without a fallback finds nothing there and keeps nothing. A method named as one of the backend does as that one does and raises; lookup and keep,
    # on the way of a call, tell the hooks of what fails and take the fallback in its place.
    __slots__ = ("_backend", "_clock", "_fallback", "_hooks", "_invalidations")

    def __init__(
        self,
        backend: AsyncPrefixedBackend,
        *,
        fallback: Fallback[AsyncBackend] | None,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        """``fallback``: under the prefix of the cache, as its backend is; the cache closes it."""
        self._backend = backend
        self._fallback = fallback
        self._hooks = hooks
        self._clock = clock

        self._invalidations = 0

    @property
    def invalidations(self) -> int:
        return self._invalidations

    # On the way of a call

    async def lookup(self, key: str, tags: tuple[str, ...]) -> Lookup:
        try:
            raw, tag_generations = await self._read(key, tags)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.GET, key, error))
            return self._lookup(key, await self._fallback_get(key), (), place=Place.FALLBACK)
        return self._lookup(key, raw, tag_generations)

    async def lookup_many(self, keys_and_tags: Sequence[KeyAndTags]) -> list[Lookup]:
        """The entries of a batch and the generations of their tags, in one call to the backend."""
        try:
            return await self._read_many(keys_and_tags)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.GET_MANY, "", error))
            return [
                self._lookup(key, await self._fallback_get(key), (), place=Place.FALLBACK)  # noqa: WPS476 - memory, nothing to win at once
                for key, _ in keys_and_tags
            ]

    async def store(self, lookup: Lookup, stored: Stored) -> bool:
        """Whether stored is kept, in the backend or in the fallback."""
        if lookup.place is Place.FALLBACK:
            return await self._store_in_fallback(lookup.key, stored)
        try:
            await self._backend.set(lookup.key, _packed(stored, lookup.tag_generations), ttl=stored.storage_seconds)
        except ValueTooLargeError as error:
            # the backend is up: the fallback would never answer it
            self._hooks.on_error(Failure(Operation.SET, lookup.key, error))
            return False
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.SET, lookup.key, error))
            return await self._store_in_fallback(lookup.key, stored)
        return True

    async def store_many(self, loaded: Sequence[tuple[Lookup, Stored]]) -> None:
        in_fallback = {lookup.key: stored for lookup, stored in loaded if lookup.place is Place.FALLBACK}
        in_backend = {lookup.key: stored for lookup, stored in loaded if lookup.place is Place.BACKEND}
        if in_backend:
            tag_generations = {lookup.key: lookup.tag_generations for lookup, _ in loaded}
            raws = {key: _packed(stored, tag_generations[key]) for key, stored in in_backend.items()}
            try:
                await self._backend.set_many(raws, ttl=max(stored.storage_seconds for stored in in_backend.values()))
            except ValueTooLargeError as error:
                self._hooks.on_error(Failure(Operation.SET_MANY, "", error))
            except BackendError as error:
                self._hooks.on_error(Failure(Operation.SET_MANY, "", error))
                in_fallback.update(in_backend)
        for key, stored in in_fallback.items():
            await self._store_in_fallback(key, stored)  # noqa: WPS476 - memory, nothing to win at once

    # By hand: a failing backend raises, as there is no load to answer with, unless the cache has
    # a fallback, which answers and keeps then. add alone needs the backend: one write of one process.

    async def get(self, key: str, tags: tuple[str, ...]) -> Lookup:
        if self._fallback is not None:
            return await self.lookup(key, tags)
        raw, tag_generations = await self._read(key, tags)
        return self._lookup(key, raw, tag_generations)

    async def get_many(self, keys_and_tags: Sequence[KeyAndTags]) -> list[Lookup]:
        if self._fallback is not None:
            return await self.lookup_many(keys_and_tags)
        return await self._read_many(keys_and_tags)

    async def set(
        self,
        key: str,
        tags: tuple[str, ...],
        stored: Stored,
    ) -> None:
        self.forget(key)
        try:
            tag_generations = await self._generations(tags)
            await self._backend.set(key, _packed(stored, tag_generations), ttl=stored.storage_seconds)
        except BackendError as error:
            if self._fallback is None:
                raise
            self._hooks.on_error(Failure(Operation.SET, key, error))
            await self._store_in_fallback(key, stored)

    async def set_many(self, entries: Mapping[KeyAndTags, Stored]) -> None:
        """One write of the backend for every key."""
        for written, _ in entries:
            self.forget(written)
        ttl = max(stored.storage_seconds for stored in entries.values())
        every_tag = list(dict.fromkeys(tag for _, tags in entries for tag in tags))
        try:
            generations = dict(zip(every_tag, await self._generations(every_tag), strict=True))
            await self._backend.set_many(
                {
                    key: _packed(stored, tuple(generations[tag] for tag in tags))
                    for (key, tags), stored in entries.items()
                },
                ttl=ttl,
            )
        except BackendError as error:
            if self._fallback is None:
                raise
            self._hooks.on_error(Failure(Operation.SET_MANY, "", error))
            for (key, _), stored in entries.items():
                await self._store_in_fallback(key, stored)  # noqa: WPS476 - memory, nothing to win at once

    async def add(
        self,
        key: str,
        tags: tuple[str, ...],
        stored: Stored,
        *,
        is_live: Callable[[Lookup], bool],
    ) -> bool:
        """Store stored unless key holds an entry is_live accepts; whether it stored, atomic as SET NX.

        An entry no call would answer with, such as an expired one or one of an old generation of
        a tag, still holds the key in the backend: it is deleted, if it is still the same, and the
        write is tried again.
        """
        tag_generations = await self._generations(tags)
        raw = _packed(stored, tag_generations)
        self.forget(key)

        for _ in range(_ADD_TRIES):
            if await self._backend.set_if_absent(key, raw, ttl=stored.storage_seconds):  # noqa: WPS476 - a write, then one after a dead entry goes
                return True
            held = await self._backend.get(key)  # noqa: WPS476
            if held is not None and is_live(self._lookup(key, held, tag_generations)):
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
        # an invalidation is rare: one write after another is fine
        step = 1 if invalidation is Invalidation.SOFT else 1 << _SOFT_BITS
        memo = active_memo()
        if memo is not None:
            memo.clear()
        try:
            for counter in _counter_keys(tags):
                await self._backend.set_if_absent(counter, _random_start())  # noqa: WPS476 - INCRBY alone would start at 1
                try:  # noqa: WPS505 - the end of a counter is a step of its invalidation
                    await self._backend.incr(counter, step)  # noqa: WPS476
                except (OverflowError, WrongTypeError):
                    # at the end of 64 bits, which Garnet tells as no integer: a start is below 2^62, so no
                    # entry stored near the end matches it, whoever of several callers starts it last
                    await self._backend.set(counter, _random_start())  # noqa: WPS476
        finally:
            # counted after the writes: a load that started meanwhile may have read the old data
            self._invalidations += 1

    def _lookup(
        self,
        key: str,
        raw: bytes | None,
        tag_generations: Generations,
        *,
        place: Place = Place.BACKEND,
    ) -> Lookup:
        """An entry cut short, of another format, or of a tag invalidated after it was stored, is no entry."""
        if raw is None:
            return Lookup(key, None, tag_generations, place)
        try:
            entry = unpack(raw)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.DECODE, key, error))
            return Lookup(key, None, tag_generations, place)
        if entry.tag_generations == tag_generations:
            return Lookup(key, entry, tag_generations, place)
        hard = [generation >> _SOFT_BITS for generation in entry.tag_generations]
        if hard == [generation >> _SOFT_BITS for generation in tag_generations]:
            # invalidated softly: stale from now on
            entry = entry._replace(stale_at=min(entry.stale_at, self._clock()))
            return Lookup(key, entry, tag_generations, place)
        return Lookup(key, None, tag_generations, place)

    async def _fallback_get(self, key: str) -> bytes | None:
        """None with no fallback, or one that fails too."""
        if self._fallback is None:
            return None
        try:
            return await self._fallback.backend.get(key)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.FALLBACK_GET, key, error))
            return None

    async def _store_in_fallback(self, key: str, stored: Stored) -> bool:
        """Keep stored in the fallback, untagged, as no invalidation reaches it while the backend is down.

        Kept while fresh, or for the ttl of the fallback if that is shorter.
        """
        if self._fallback is None:
            return False
        fresh_seconds, ttl = stored.fresh_seconds, self._fallback.ttl
        try:
            await self._fallback.backend.set(
                key, _packed(stored, ()), ttl=min(fresh_seconds, ttl) if fresh_seconds > 0 else ttl
            )
        except (BackendError, ValueTooLargeError) as error:
            self._hooks.on_error(Failure(Operation.FALLBACK_SET, key, error))
            return False
        return True

    async def _read_many(self, keys_and_tags: Sequence[KeyAndTags]) -> list[Lookup]:
        """The entries and the generations of their tags in one call to the backend, which may raise."""
        counters = list(dict.fromkeys(counter for _, tags in keys_and_tags for counter in _counter_keys(tags)))
        raws = await self._backend.get_many([*(key for key, _ in keys_and_tags), *counters])
        generations = await self._read_or_start_generations(counters, raws[len(keys_and_tags) :])
        by_counter = dict(zip(counters, generations, strict=True))
        return [
            self._lookup(key, raw, tuple(by_counter[counter] for counter in _counter_keys(tags)))
            for (key, tags), raw in zip(keys_and_tags, raws, strict=False)
        ]

    async def _generations(self, tags: Sequence[str]) -> Generations:
        """The generations of tags, for an entry stored now: a counter that is missing starts."""
        if not tags:
            return ()
        counters = _counter_keys(tags)
        return await self._read_or_start_generations(counters, await self._backend.get_many(counters))

    async def _read(self, key: str, tags: Sequence[str]) -> _Read:
        if not tags:
            return await self._backend.get(key), ()
        counters = _counter_keys(tags)
        raws = await self._backend.get_many([key, *counters])
        return raws[0], await self._read_or_start_generations(counters, raws[1:])

    async def _read_or_start_generations(self, counters: Sequence[str], raws: Sequence[bytes | None]) -> Generations:
        parsed = [_parse_generation(raw) for raw in raws if raw is not None]
        if len(parsed) == len(raws):
            return tuple(parsed)
        pairs = zip(counters, raws, strict=True)
        return tuple([await self._counter_or_create(counter, raw) for counter, raw in pairs])  # noqa: WPS476 - once per new tag

    async def _counter_or_create(self, counter: str, raw: bytes | None) -> int:
        if raw is not None:
            return _parse_generation(raw)
        start = _random_start()
        if await self._backend.set_if_absent(counter, start):
            return _parse_generation(start)
        created = await self._backend.get(counter)
        return _parse_generation(created or start)


type _Read = tuple[bytes | None, Generations]


def _counter_keys(tags: Sequence[str]) -> list[str]:
    return [KeyPrefix.TAG + tag for tag in tags]


def _random_start() -> bytes:
    return str(random.getrandbits(_GENERATION_BITS)).encode()


def _parse_generation(raw: bytes) -> int:
    try:
        return int(raw)
    except ValueError as error:
        msg = "a tag counter is not an integer"
        raise CodecError(msg) from error


def _packed(stored: Stored, tag_generations: Generations) -> bytes:
    return pack(stored.entry._replace(tag_generations=tag_generations))
