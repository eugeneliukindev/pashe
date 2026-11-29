from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, final, override

from pashe._internal.async_.backends.backend import AsyncScanningBackend
from pashe._internal.checks import FUNCTION, validate_type
from pashe._internal.counters import parse_counter, validate_int64
from pashe.errors import InvalidOptionsError, ValueTooLargeError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence


class AsyncMemoryBackend(AsyncScanningBackend):
    """A backend in memory, with a TTL per entry, safe for threads; past its limits it evicts by SIEVE.

    SIEVE (Zhang et al., NSDI 2024) keeps entries in the order they came, and a hit only marks one
    as read: no entry moves. A hand walks from the oldest, spares a read entry once, and evicts the
    first unread one, so an entry read once and never again goes soon, and one read often stays.

    Only the caches over this object see its entries. Expired entries are never returned; they are dropped
    when read or evicted, there is no background purge.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend(max_entries=10_000, max_bytes=64 * 1024 * 1024))
    """

    __slots__ = (
        "_clock",
        "_entries",
        "_hand",
        "_lock",
        "_max_bytes",
        "_max_entries",
        "_newest",
        "_oldest",
        "_used_bytes",
    )

    def __init__(
        self,
        *,
        max_entries: int = 1000,
        max_bytes: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create an empty backend.

        Args:
            max_entries: the most entries it keeps; past it one is evicted by SIEVE.
            max_bytes: the most bytes keys and values may take together, Python overhead not
                counted; None means no limit.
            clock: seconds of a monotonic clock, for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: a limit is not positive.
        """
        validate_type("max_entries", max_entries, int)
        validate_type("max_bytes", max_bytes, int | None)
        validate_type("clock", clock, FUNCTION)

        if max_entries <= 0:
            msg = f"max_entries is {max_entries}: the most entries the backend keeps, 1 or more"
            raise InvalidOptionsError(msg)
        if max_bytes is not None and max_bytes <= 0:
            msg = f"max_bytes is {max_bytes}: the most bytes the backend keeps, 1 or more, or None for no limit"
            raise InvalidOptionsError(msg)

        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._clock = clock

        self._lock = threading.Lock()
        # The entries in the order they came, linked by their keys from the oldest to the newest; the
        # hand of SIEVE is the next one it looks at, None for the oldest.
        self._entries: dict[str, _Entry] = {}
        self._oldest: str | None = None
        self._newest: str | None = None
        self._hand: str | None = None
        self._used_bytes = 0  # bytes of all keys and values

    @property
    @override
    def shared_by_processes(self) -> bool:
        return False

    @override
    async def get(self, key: str, /) -> bytes | None:
        with self._lock:
            return self._value(key)

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        with self._lock:
            return [self._value(key) for key in keys]

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        """Store value under key, replacing the entry and its TTL.

        Args:
            key: the key of the entry.
            value: the bytes to store.
            ttl: seconds the entry lives, positive; None means no expiry.

        Raises:
            ValueTooLargeError: value does not fit into max_bytes; the old entry is gone too.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.set("k", b"v", ttl=60)
        """
        with self._lock:
            self._put(key, value, self._expires_at(ttl))

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        """Store all values with the same TTL.

        Args:
            values: the bytes to store under each key.
            ttl: seconds the entry lives, positive; None means no expiry.

        Raises:
            ValueTooLargeError: a value does not fit into max_bytes; the others are stored.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.set_many({"a": b"1", "b": b"2"}, ttl=60)
        """
        too_large: ValueTooLargeError | None = None
        with self._lock:
            expires_at = self._expires_at(ttl)
            for key, value in values.items():
                try:
                    self._put(key, value, expires_at)
                except ValueTooLargeError as error:
                    too_large = error
        if too_large is not None:
            raise too_large

    @override
    async def set_if_absent(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        with self._lock:
            live = self._live(key)
            if live is not None and live.value != value:
                return False
            expires_at = self._expires_at(ttl)
            self._put(key, value, expires_at, pinned=expires_at is not None)
            return True

    @override
    async def delete(self, key: str, /) -> bool:
        with self._lock:
            if self._live(key) is None:
                return False
            self._remove(key)
            return True

    async def delete_many(self, keys: Iterable[str], /) -> int:
        """Remove all keys.

        Args:
            keys: the keys to remove.

        Returns:
            How many existed, a key named twice counting once.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.set_many({"a": b"1", "b": b"2"})
            >>> await backend.delete_many(["a", "b", "b", "c"])
            2
        """
        with self._lock:
            live = {key for key in keys if self._live(key) is not None}
            for key in live:
                self._remove(key)
            return len(live)

    @override
    async def delete_starting_with(self, prefix: str, /, *, sparing: str = "") -> int:
        with self._lock:
            matching = [key for key in self._entries if key.startswith(prefix)]
            live = [
                key for key in matching if not (sparing and key.startswith(sparing)) and self._live(key) is not None
            ]
            for key in live:
                self._remove(key)
            return len(live)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        """Add by to the integer under key, creating it from 0 if absent.

        Args:
            key: the key of the entry.
            by: what to add; negative to subtract.
            ttl: seconds the entry lives when it is created; an existing entry keeps its TTL.

        Returns:
            The integer after the addition.

        Raises:
            WrongTypeError: the value is not an integer.
            OverflowError: the result does not fit into 64 bits; the value is left as it was.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.incr("n", 5)
            5
        """
        with self._lock:
            entry = self._live(key)
            if entry is None:
                entry = _Entry(b"0", self._expires_at(ttl))
            validate_int64("memory.by", by)
            new = parse_counter("memory", entry.value) + by
            validate_int64("memory.result", new)
            self._put(key, str(new).encode(), entry.expires_at, pinned=entry.expires_at is not None)
            return new

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        with self._lock:
            entry = self._live(key)
            if entry is None:
                return False
            entry.expires_at = self._clock() + ttl
            return True

    @override
    async def ttl(self, key: str, /) -> float | None:
        with self._lock:
            entry = self._live(key)
            if entry is None:
                return None
            if entry.expires_at is None:
                return math.inf
            return entry.expires_at - self._clock()

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        with self._lock:
            entry = self._live(key)
            if entry is None or entry.value != value:
                return False
            self._remove(key)
            return True

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        with self._lock:
            entry = self._live(key)
            if entry is None or entry.value != value:
                return False
            entry.expires_at = self._clock() + ttl
            return True

    async def clear(self) -> None:
        """Remove every entry.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.set("k", b"v")
            >>> await backend.clear()
            >>> await backend.get("k") is None
            True
        """
        with self._lock:
            self._entries.clear()
            self._oldest = None
            self._newest = None
            self._hand = None
            self._used_bytes = 0

    @override
    async def ping(self) -> None:
        """Do nothing: memory is always reachable."""

    @override
    async def aclose(self) -> None:
        """Do nothing: entries stay readable."""

    @override
    def __repr__(self) -> str:
        return f"{type(self).__name__}(entries={len(self._entries)}, max_entries={self._max_entries})"

    def _live(self, key: str) -> _Entry | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if _is_expired(entry, self._clock()):
            self._remove(key)
            return None
        entry.read = True
        return entry

    def _put(
        self,
        key: str,
        value: bytes,
        expires_at: float | None,
        *,
        pinned: bool = False,
    ) -> None:
        if key in self._entries:
            self._remove(key)

        size = _size(key, value)
        if self._max_bytes is not None and size > self._max_bytes:
            raise ValueTooLargeError(size, self._max_bytes)

        self._entries[key] = _Entry(value, expires_at, pinned, older=self._newest)
        if self._newest is None:
            self._oldest = key
        else:
            self._entries[self._newest].newer = key
        self._newest = key
        self._used_bytes += size
        self._evict()

    def _evict(self) -> None:
        """Evict by SIEVE until the limits hold; the newest entry always fits.

        A live lock or counter is spared as a read entry is, and goes only once nothing else is left.
        """
        # shortcut: walks past the live locks and counters each time, fine while they are few; keep them apart if not
        now = self._clock()
        while len(self._entries) > self._max_entries or (
            self._max_bytes is not None and self._used_bytes > self._max_bytes
        ):
            victim = self._victim(now)
            self._hand = victim  # removed, it moves on to the next newer one
            self._remove(victim)

    def _victim(self, now: float) -> str:
        """The entry the hand stops at: the first one not read since it passed, nor live state."""
        key = self._oldest if self._hand is None else self._hand
        for _ in range(2 * len(self._entries)):  # two rounds clear every mark: then only state is left
            entry = self._entries[key]  # type: ignore[index]  # a key of the list: it links only those
            spared = entry.read or (entry.pinned and not _is_expired(entry, now))
            if key != self._newest and not spared:
                return key  # type: ignore[return-value]  # as above
            entry.read = False
            key = self._oldest if entry.newer is None else entry.newer
        return self._oldest  # type: ignore[return-value]  # more entries than the limit: one at least

    def _remove(self, key: str) -> None:
        entry = self._entries.pop(key)
        self._used_bytes -= _size(key, entry.value)
        if self._hand == key:  # SIEVE goes on from the next newer one
            self._hand = entry.newer
        if entry.older is None:
            self._oldest = entry.newer
        else:
            self._entries[entry.older].newer = entry.newer
        if entry.newer is None:
            self._newest = entry.older
        else:
            self._entries[entry.newer].older = entry.older

    def _value(self, key: str) -> bytes | None:
        entry = self._live(key)
        return entry and entry.value

    def _expires_at(self, ttl: float | None) -> float | None:
        return None if ttl is None else self._clock() + ttl


@final
@dataclass(slots=True)
class _Entry:
    value: bytes
    expires_at: float | None  # a reading of the clock; None means no expiry
    pinned: bool = False  # set_if_absent or incr with a TTL: state, not a copy, so it is evicted last
    read: bool = False  # read since SIEVE last passed it
    older: str | None = None  # the key of the entry that came before it
    newer: str | None = None  # the key of the entry that came after it


def _is_expired(entry: _Entry, now: float) -> bool:
    return entry.expires_at is not None and now >= entry.expires_at


def _size(key: str, value: bytes) -> int:
    return len(key.encode()) + len(value)
