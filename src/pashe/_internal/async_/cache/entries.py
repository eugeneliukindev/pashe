from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Expired, Found, NotFound
from pashe._internal.cache.entry import Encoded, Entry, OnOutage, Place, Stored
from pashe.errors import CodecError, InvalidOptionsError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.entry import Lookup
    from pashe._internal.cache.policy import Policy
    from pashe._internal.cache.result_format import ResultFormat
    from pashe._internal.keys.function import KeyAndTags
    from pashe.hooks import Hook


@final
class AsyncEntries[R]:
    # The results of one cached function in the storage: what is found under a key says how a call may be
    # answered, and a result is kept as its policy and its format say. What the policy or the format
    # cannot use goes to the hooks, as a miss, not an error.
    __slots__ = ("_hooks", "_policy", "_result_format", "_writes", "storage")

    def __init__(
        self,
        policy: Policy,
        *,
        storage: AsyncStorage,
        result_format: ResultFormat[R],
        hooks: Hook,
    ) -> None:
        self._policy = policy
        # of the cache: what every function of it shares
        self.storage = storage
        self._result_format = result_format
        self._hooks = hooks

        self._writes = 0

    @property
    def writes(self) -> int:
        """How many times this process stored or deleted results by hand: what a load before one returned is old."""
        return self._writes

    async def find(
        self,
        key: str,
        tags: tuple[str, ...],
        now: float,
        *,
        on_outage: OnOutage,
    ) -> Found[R]:
        return self._found(await self.storage.read(key, tags, now, on_outage=on_outage), now)

    async def find_many(
        self,
        keys_and_tags: Sequence[KeyAndTags],
        now: float,
        *,
        on_outage: OnOutage,
    ) -> list[Found[R]]:
        """As find for each, in one read of the backend."""
        lookups = await self.storage.read_many(keys_and_tags, now, on_outage=on_outage)
        return [self._found(lookup, now) for lookup in lookups]

    async def pass_over(
        self,
        key: str,
        tags: tuple[str, ...],
        now: float,
    ) -> Found[R]:
        """Nothing, whatever is stored: for a load whose result is kept in place of it. What is stored is not decoded."""
        return Found(None, None, await self.storage.read(key, tags, now, on_outage=OnOutage.WORK_AROUND))

    async def pass_over_many(self, keys_and_tags: Sequence[KeyAndTags], now: float) -> list[Found[R]]:
        lookups = await self.storage.read_many(keys_and_tags, now, on_outage=OnOutage.WORK_AROUND)
        return [Found(None, None, lookup) for lookup in lookups]

    async def keep(
        self,
        found: Found[R],
        result: R,
        *,
        load_seconds: float,
        now: float,
    ) -> float | None:
        """Store a loaded result; its stale_at, or None when the policy or the backend kept nothing."""
        encoded = self._encode_loaded(found, result, load_seconds=load_seconds, now=now)
        if encoded is None or not await self.storage.write(found.lookup, encoded):
            return None
        return encoded.entry.stale_at

    async def keep_many(
        self,
        loaded: Sequence[_Loaded[R]],
        *,
        load_seconds: float,
        now: float,
    ) -> list[float | None]:
        """As keep for each, in one write of the backend."""
        every = [self._encode_loaded(found, result, load_seconds=load_seconds, now=now) for found, result in loaded]
        to_store = [
            (found.lookup, encoded) for (found, _), encoded in zip(loaded, every, strict=True) if encoded is not None
        ]
        kept = iter(await self.storage.write_many(to_store))
        return [encoded.entry.stale_at if encoded is not None and next(kept) else None for encoded in every]

    async def replace(
        self,
        found: Found[R],
        result: R,
        *,
        load_seconds: float,
        now: float,
    ) -> None:
        """Store a loaded result in place of the stored one; one the policy does not store deletes it."""
        encoded = self._encode_loaded(found, result, load_seconds=load_seconds, now=now)
        if encoded is not None:
            await self.storage.write(found.lookup, encoded)
        elif found.lookup.place is Place.BACKEND:
            # the fallback keeps none
            await self.storage.delete(found.lookup.key)

    async def replace_many(
        self,
        loaded: Sequence[_Loaded[R]],
        left_out: Sequence[Found[R]],
        *,
        load_seconds: float,
        now: float,
    ) -> None:
        """As replace for each, in one write of the backend; what the load left out is deleted too."""
        every = [
            (found, self._encode_loaded(found, result, load_seconds=load_seconds, now=now)) for found, result in loaded
        ]
        await self.storage.write_many([(found.lookup, encoded) for found, encoded in every if encoded is not None])
        unstored = [*(found for found, encoded in every if encoded is None), *left_out]
        to_delete = [found.lookup.key for found in unstored if found.lookup.place is Place.BACKEND]
        if to_delete:
            await self.storage.delete_many(to_delete)

    async def keep_not_found(self, found: Found[R], now: float) -> None:
        fresh_seconds = self._policy.negative_fresh_seconds()
        if fresh_seconds is None:
            return
        entry = Entry(
            now + fresh_seconds,
            load_seconds=0,
            negative=True,
            compressed=False,
            type_fingerprint=self._result_format.type_fingerprint,
            payload=b"",
        )
        await self.storage.write(found.lookup, Encoded(entry, fresh_seconds, storage_seconds=fresh_seconds))

    async def put(
        self,
        key: str,
        tags: tuple[str, ...],
        result: R,
        *,
        now: float,
        ttl: float | None = None,
    ) -> None:
        """Store a result given by hand; one the policy does not store deletes the stored one.

        ``ttl``: seconds in place of the ttl of the policy.
        """
        # before the write: a load that ends after it must not overwrite it
        self._writes += 1
        encoded = self._encode_given(result, key=key, now=now, ttl=ttl)
        if encoded is None:
            await self.storage.delete(key)
            return
        await self.storage.put(key, tags, encoded)

    async def put_many(
        self,
        by_key_and_tags: Mapping[KeyAndTags, R],
        now: float,
        *,
        ttl: float | None = None,
    ) -> None:
        """As put for each, in one write of the backend."""
        self._writes += 1
        every = {
            key_and_tags: self._encode_given(result, key=key_and_tags.key, now=now, ttl=ttl)
            for key_and_tags, result in by_key_and_tags.items()
        }
        kept = {key_and_tags: encoded for key_and_tags, encoded in every.items() if encoded is not None}
        unstored = [key for key, _ in every.keys() - kept.keys()]
        if unstored:
            await self.storage.delete_many(unstored)
        if kept:
            await self.storage.put_many(kept)

    async def add(
        self,
        key: str,
        tags: tuple[str, ...],
        result: R,
        *,
        now: float,
        ttl: float | None = None,
    ) -> bool:
        """Store result unless a call would answer from key now; whether it stored. ``ttl`` as in put."""
        encoded = self._encode_given(result, key=key, now=now, ttl=ttl)
        if encoded is None:
            return False
        self._writes += 1
        return await self.storage.add(
            key, tags, encoded, now=now, is_live=lambda lookup: self._found(lookup, now).answer is not None
        )

    async def delete(self, key: str) -> bool:
        self._writes += 1
        return await self.storage.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        self._writes += 1
        return await self.storage.delete_many(keys)

    def _found(self, lookup: Lookup, now: float) -> Found[R]:
        entry = lookup.entry
        if entry is None or not self._result_format.matches(entry):
            return Found(None, None, lookup)
        if entry.negative:
            return Found(NotFound(now) if now < entry.stale_at else None, None, lookup)

        try:
            result = self._result_format.decode(entry)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.DECODE, lookup.key, error))
            return Found(None, None, lookup)

        answer = self._policy.answer_for(Stored(entry, result), now, fresh_status=lookup.fresh_status)
        if answer is None:
            return Found(None, Expired(result, entry.stale_at, entry.load_seconds), lookup)
        return Found(answer, None, lookup)

    def _encode_loaded(
        self,
        found: Found[R],
        result: R,
        *,
        load_seconds: float,
        now: float,
    ) -> Encoded | None:
        if not self._policy.should_store_loaded(result, load_seconds):
            return None
        return self._encode(result, key=found.lookup.key, load_seconds=load_seconds, ttl=None, now=now)

    def _encode_given(
        self,
        result: R,
        *,
        key: str,
        now: float,
        ttl: float | None,
    ) -> Encoded | None:
        """How long a load takes does not count."""
        if not self._policy.should_store(result):
            return None
        return self._encode(result, key=key, load_seconds=0, ttl=ttl, now=now)

    def _encode(
        self,
        result: R,
        *,
        key: str,
        load_seconds: float,
        ttl: float | None,
        now: float,
    ) -> Encoded | None:
        try:
            fresh_seconds = self._policy.fresh_seconds(result, ttl=ttl)
        except InvalidOptionsError as error:
            self._hooks.on_error(Failure(Operation.TTL, key, error))
            return None
        if fresh_seconds is None:
            return None

        try:
            payload, compressed = self._result_format.encode(result)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.ENCODE, key, error))
            return None
        if not self._policy.fits(payload):
            return None

        entry = Entry(
            now + fresh_seconds,
            load_seconds=load_seconds,
            negative=False,
            compressed=compressed,
            type_fingerprint=self._result_format.type_fingerprint,
            payload=payload,
        )
        return Encoded(entry, fresh_seconds, self._policy.storage_seconds(fresh_seconds))


type _Loaded[R] = tuple[Found[R], R]
