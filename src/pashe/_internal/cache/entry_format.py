"""How a result of a cached function becomes an entry, and back."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.entry import Entry, Stored
from pashe._internal.cache.value_types import fingerprint
from pashe.errors import CodecError, InvalidOptionsError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from pashe._internal.cache.entry import Lookup
    from pashe._internal.cache.policy import Policy
    from pashe.codecs import Codec
    from pashe.compressors import Compressor
    from pashe.hooks import Hook


@final
class EntryFormat:
    # How the results of one cached function become entries and back. Its policy decides which are
    # stored and for how long, the codec and the compressor make the payload, and the fingerprint
    # of the type tells an entry of another type. What fails on the way goes to the hooks, as a
    # miss, not an error.
    __slots__ = ("_codec", "_compressor", "_hooks", "_policy", "_type", "_type_fingerprint")

    def __init__(
        self,
        policy: Policy,
        type_: object,
        *,
        codec: Codec,
        compressor: Compressor,
        hooks: Hook,
    ) -> None:
        self._policy = policy
        self._type: Any = type_
        self._codec = codec
        self._compressor = compressor
        self._hooks = hooks

        self._type_fingerprint = fingerprint(type_)

    def encode_loaded(
        self,
        result: object,
        *,
        load_seconds: float,
        key: str,
        now: float,
    ) -> Stored | None:
        """``key`` names a failure for the hooks."""
        if not self._policy.should_store_loaded(result, load_seconds):
            return None
        return self._encode(result, key=key, load_seconds=load_seconds, ttl=None, now=now)

    def encode(
        self,
        result: object,
        *,
        key: str,
        now: float,
        ttl: float | None = None,
    ) -> Stored | None:
        """A result set by hand: how long a load takes does not count; ``ttl`` in place of the policy's."""
        if not self._policy.should_store(result):
            return None
        return self._encode(result, key=key, load_seconds=0, ttl=ttl, now=now)

    def encode_not_found(self, now: float) -> Stored | None:
        fresh_seconds = self._policy.negative_fresh_seconds()
        if fresh_seconds is None:
            return None
        entry = Entry(
            now + fresh_seconds,
            load_seconds=0,
            negative=True,
            compressed=False,
            type_fingerprint=self._type_fingerprint,
            tag_generations=(),
            payload=b"",
        )
        return Stored(entry, None, fresh_seconds, storage_seconds=fresh_seconds)

    def decode(self, lookup: Lookup) -> Stored | None:
        """None for no entry, or one stored as another type, such as before a deploy changed it."""
        entry = lookup.entry
        if entry is None or entry.type_fingerprint != self._type_fingerprint:
            return None
        if entry.negative:
            return Stored(entry, None)
        try:
            data = self._compressor.decompress(entry.payload) if entry.compressed else entry.payload
            return Stored(entry, self._codec.decode(data, self._type))
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.DECODE, lookup.key, error))
            return None

    def _encode(
        self,
        result: object,
        *,
        key: str,
        load_seconds: float,
        ttl: float | None,
        now: float,
    ) -> Stored | None:
        try:
            fresh_seconds = self._policy.fresh_seconds(result, ttl=ttl)
        except InvalidOptionsError as error:
            self._hooks.on_error(Failure(Operation.TTL, key, error))
            return None
        if fresh_seconds is None:
            return None
        # A miss answers with the result itself: a type validate took comes back from the codec as it
        # went in. One left open by Any, or by no annotation, may come back as another type on a hit.
        try:
            data = self._codec.encode(result)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.ENCODE, key, error))
            return None
        payload = data
        if len(data) >= self._compressor.min_bytes:
            packed = self._compressor.compress(data)
            if len(packed) < len(data):
                payload = packed
        max_bytes = self._policy.store.max_bytes
        if max_bytes is not None and len(payload) > max_bytes:
            return None
        entry = Entry(
            now + fresh_seconds,
            load_seconds=load_seconds,
            negative=False,
            compressed=payload is not data,
            type_fingerprint=self._type_fingerprint,
            tag_generations=(),
            payload=payload,
        )
        return Stored(entry, result, fresh_seconds, self._policy.storage_seconds(fresh_seconds))
