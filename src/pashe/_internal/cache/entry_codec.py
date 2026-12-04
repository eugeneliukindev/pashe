"""How the results of a cached function become entries, and how an entry answers a call."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Answer, NotFoundAnswer, StaleResult
from pashe._internal.cache.entry import Entry, EntryKind, NewEntry, Packing
from pashe.errors import CipherError, CodecError, CompressorError, InvalidOptionsError
from pashe.hooks import CacheStatus, ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe._internal.cache.entry import StoredEntry
    from pashe._internal.cache.payload_codec import PayloadCodec
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.entry_key import EntryKey
    from pashe.hooks import Hook


@final
class EntryCodec[R]:
    # The policy decides whether a result is stored, for how long, and what an entry answers now; the payload codec
    # makes its bytes. What they cannot use goes to the hooks, as a miss, not an error: None is a result not stored.
    __slots__ = ("_clock", "_hooks", "_payload_codec", "_policy")

    def __init__(
        self,
        policy: Policy,
        payload_codec: PayloadCodec[R],
        *,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._policy = policy
        self._payload_codec = payload_codec
        self._hooks = hooks
        self._clock = clock

    def decode(self, stored: StoredEntry) -> tuple[Answer[R] | NotFoundAnswer | None, StaleResult[R] | None]:
        """What stored answers a call with now, and the stale result that may answer instead; None for each it has not.

        An entry of another type, as a deploy changed it, or one that cannot be read back, answers nothing.
        """
        entry, entry_key = stored.entry, stored.entry_key
        if entry is None or entry.type_fingerprint != self._payload_codec.type_fingerprint:
            return None, None

        now = self._clock()
        if entry.kind is EntryKind.NOT_FOUND:
            return (NotFoundAnswer(key=entry_key.stored_key) if now < entry.stale_at else None), None

        try:
            result = self._payload_codec.decode(entry, entry_key.stored_key)
        except (CodecError, CompressorError, CipherError) as error:
            self._hooks.on_error(ErrorEvent(Operation.DECODE, entry_key.key, error))
            return None, None

        answer = self._policy.fresh_answer(result, entry, now, place=stored.place)
        return answer, (self._policy.stale_result(result, entry, now) if answer is None else None)

    def encode_loaded(
        self,
        result: R,
        *,
        entry_key: EntryKey,
        load_seconds: float,
    ) -> NewEntry | None:
        if not self._policy.should_store_loaded(result, load_seconds):
            return None

        return self._encode(result, entry_key=entry_key, load_seconds=load_seconds, ttl=None)

    def encode(
        self,
        result: R,
        *,
        entry_key: EntryKey,
        ttl: float | None,
    ) -> NewEntry | None:
        """A result given by hand: how long a load takes does not count. ``ttl`` in place of the policy's."""
        if not self._policy.should_store(result):
            return None

        return self._encode(result, entry_key=entry_key, load_seconds=0, ttl=ttl)

    def encode_not_found(self) -> NewEntry | None:
        """None unless NotFound stores it."""
        fresh_seconds = self._policy.not_found_fresh_seconds()
        if fresh_seconds is None:
            return None

        made_at = self._clock()
        entry = Entry(
            stale_at=made_at + fresh_seconds,
            load_seconds=0,
            kind=EntryKind.NOT_FOUND,
            packing=Packing.PLAIN,
            type_fingerprint=self._payload_codec.type_fingerprint,
            payload=b"",
        )
        return NewEntry(entry=entry, made_at=made_at, fresh_seconds=fresh_seconds, lifetime_seconds=fresh_seconds)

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
        entry_key: EntryKey,
        load_seconds: float,
        ttl: float | None,
    ) -> NewEntry | None:
        try:
            fresh_seconds = self._policy.fresh_seconds(result, ttl=ttl)
        except InvalidOptionsError as error:
            self._hooks.on_error(ErrorEvent(Operation.TTL, entry_key.key, error))
            return None
        if fresh_seconds is None:
            return None

        try:
            payload, packing = self._payload_codec.encode(result, entry_key.stored_key)
        except (CodecError, CompressorError, CipherError) as error:
            self._hooks.on_error(ErrorEvent(Operation.ENCODE, entry_key.key, error))
            return None
        if not self._policy.fits_max_bytes(payload):
            return None

        made_at = self._clock()
        entry = Entry(
            stale_at=made_at + fresh_seconds,
            load_seconds=load_seconds,
            kind=EntryKind.RESULT,
            packing=packing,
            type_fingerprint=self._payload_codec.type_fingerprint,
            payload=payload,
        )
        lifetime_seconds = self._policy.lifetime_seconds(fresh_seconds)
        return NewEntry(entry=entry, made_at=made_at, fresh_seconds=fresh_seconds, lifetime_seconds=lifetime_seconds)
