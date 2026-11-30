"""How the results of a cached function become entries, and how an entry answers a call."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Answer, CachedResult, NotFound
from pashe._internal.cache.entry import Entry, EntryKind, NewEntry
from pashe._internal.cache.tag_versions import Validity
from pashe.errors import CodecError, InvalidOptionsError
from pashe.hooks import CacheStatus, Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe._internal.cache.entry import StoredEntry
    from pashe._internal.cache.policy import Policy
    from pashe._internal.cache.result_codec import ResultCodec
    from pashe.hooks import Hook


@final
class EntryFormat[R]:
    # A policy decides, a result codec makes the payload. What they cannot use goes to the hooks, as a miss,
    # not an error: None is a result that is not stored.
    __slots__ = ("_clock", "_hooks", "_key_prefix", "_policy", "_result_codec")

    def __init__(
        self,
        policy: Policy,
        result_codec: ResultCodec[R],
        *,
        hooks: Hook,
        key_prefix: str,
        clock: Callable[[], float],
    ) -> None:
        """``key_prefix``: of the cache, which the key of a NotFound starts with."""
        self._policy = policy
        self._result_codec = result_codec
        self._hooks = hooks
        self._key_prefix = key_prefix
        self._clock = clock

    def decode(self, stored: StoredEntry, last_write: object) -> CachedResult[R]:
        """What stored says of a call now. ``last_write``: kept in what it returns, as given."""
        entry = stored.entry
        if entry is None or not self._result_codec.matches(entry):
            return CachedResult(answer=None, stale=None, stored=stored, last_write=last_write)
        now = self._clock()
        if stored.validity is Validity.INVALIDATED_SOFTLY:
            entry = dataclasses.replace(entry, stale_at=min(entry.stale_at, now))
        if entry.kind is EntryKind.NOT_FOUND:
            not_found = NotFound(key=self._key_prefix + stored.key) if now < entry.stale_at else None
            return CachedResult(answer=not_found, stale=None, stored=stored, last_write=last_write)

        try:
            result = self._result_codec.decode(entry)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.DECODE, stored.key, error))
            return CachedResult(answer=None, stale=None, stored=stored, last_write=last_write)

        answer = self._policy.answer_for(result, entry, now, place=stored.place)
        stale = self._policy.stale_result(result, entry, now) if answer is None else None
        return CachedResult(answer=answer, stale=stale, stored=stored, last_write=last_write)

    def encode_loaded(
        self,
        result: R,
        *,
        key: str,
        load_seconds: float,
    ) -> NewEntry | None:
        if not self._policy.should_store_loaded(result, load_seconds):
            return None
        return self._encode(result, key=key, load_seconds=load_seconds, ttl=None)

    def encode(
        self,
        result: R,
        *,
        key: str,
        ttl: float | None,
    ) -> NewEntry | None:
        """A result given by hand: how long a load takes does not count. ``ttl`` in place of the policy's."""
        if not self._policy.should_store(result):
            return None
        return self._encode(result, key=key, load_seconds=0, ttl=ttl)

    def encode_not_found(self) -> NewEntry | None:
        """None unless Negative keeps it."""
        fresh_seconds = self._policy.not_found_fresh_seconds()
        if fresh_seconds is None:
            return None
        made_at = self._clock()
        entry = Entry(
            stale_at=made_at + fresh_seconds,
            load_seconds=0,
            kind=EntryKind.NOT_FOUND,
            compressed=False,
            type_fingerprint=self._result_codec.type_fingerprint,
            payload=b"",
        )
        return NewEntry(entry=entry, made_at=made_at, fresh_seconds=fresh_seconds, storage_seconds=fresh_seconds)

    def answer_loaded(
        self,
        result: R,
        new: NewEntry | None,
        *,
        load_seconds: float,
    ) -> Answer[R]:
        """The answer a loaded result makes. ``new``: as it is stored; None when it is not."""
        return Answer(
            result=result,
            status=CacheStatus.MISS,
            answered_at=self._clock() if new is None else new.made_at,
            load_seconds=load_seconds,
            stale_at=None if new is None else new.entry.stale_at,
        )

    def _encode(
        self,
        result: R,
        *,
        key: str,
        load_seconds: float,
        ttl: float | None,
    ) -> NewEntry | None:
        try:
            fresh_seconds = self._policy.fresh_seconds(result, ttl=ttl)
        except InvalidOptionsError as error:
            self._hooks.on_error(Failure(Operation.TTL, key, error))
            return None
        if fresh_seconds is None:
            return None

        try:
            payload, compressed = self._result_codec.encode(result)
        except CodecError as error:
            self._hooks.on_error(Failure(Operation.ENCODE, key, error))
            return None
        if not self._policy.fits(payload):
            return None

        made_at = self._clock()
        entry = Entry(
            stale_at=made_at + fresh_seconds,
            load_seconds=load_seconds,
            kind=EntryKind.RESULT,
            compressed=compressed,
            type_fingerprint=self._result_codec.type_fingerprint,
            payload=payload,
        )
        storage_seconds = self._policy.storage_seconds(fresh_seconds)
        return NewEntry(entry=entry, made_at=made_at, fresh_seconds=fresh_seconds, storage_seconds=storage_seconds)
