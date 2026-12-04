from __future__ import annotations

import functools
import math
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.counters import parse_counter, validate_int64
from pashe._internal.checks import validate_type
from pashe.errors import EntryTooLargeError, InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence


class AsyncMemoryBackend(AsyncBackend):  # noqa: WPS214 - a method for each of the contract, and its own helpers
    """A backend in memory, with a TTL per entry, safe for threads; past its limits it evicts by SIEVE.

    SIEVE (Zhang et al., NSDI 2024) keeps entries in the order they came, and a hit only marks one
    as read: no entry moves. A hand walks from the oldest, spares a read entry once, and evicts the
    first unread one, so an entry read once and never again goes soon, and one read often stays.

    Its entries live in this object alone. Expired entries are never returned; they are deleted
    when read or evicted, with no deletion in the background.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend(max_entries=10_000, max_bytes=64 * 1024 * 1024))
    """

    __slots__ = (
        "_clock",
        "_entries",
        "_lock",
        "_max_bytes",
        "_max_entries",
        "_sieve",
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
            max_entries: the most entries it stores; past it one is evicted by SIEVE.
            max_bytes: the most bytes keys and values may take together, Python overhead not
                counted; None means no limit.
            clock: seconds of a monotonic clock, for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: a limit is not positive.
        """
        validate_type("max_entries", max_entries, int)
        validate_type("max_bytes", max_bytes, int | None)

        if max_entries <= 0:
            msg = f"max_entries is {max_entries}: the most entries the backend stores, 1 or more"
            raise InvalidOptionsError(msg)
        if max_bytes is not None and max_bytes <= 0:
            msg = f"max_bytes is {max_bytes}: the most bytes the backend stores, 1 or more, or None for no limit"
            raise InvalidOptionsError(msg)

        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._clock = clock

        self._lock = threading.Lock()
        self._entries: dict[str, _Entry] = {}
        self._sieve = _Sieve()
        self._used_bytes = 0

    @property
    @override
    def shared_by_processes(self) -> bool:
        return False

    @override
    async def get(self, key: str, /) -> bytes | None:
        with self._lock:
            return self._live_value(key)

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        with self._lock:
            return [self._live_value(key) for key in keys]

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
            EntryTooLargeError: value does not fit into max_bytes; the old entry is gone too.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.set("k", b"v", ttl=60)
        """
        with self._lock:
            self._set(key, value, self._expires_at(ttl))

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        """Store all values with the same TTL.

        Args:
            values: the bytes to store under each key.
            ttl: seconds the entry lives, positive; None means no expiry.

        Raises:
            EntryTooLargeError: a value does not fit into max_bytes; the others are stored.

        Examples:
            >>> from pashe.backends import AsyncMemoryBackend
            >>> backend = AsyncMemoryBackend()
            >>> await backend.set_many({"a": b"1", "b": b"2"}, ttl=60)
        """
        too_large: EntryTooLargeError | None = None
        with self._lock:
            expires_at = self._expires_at(ttl)
            for key, value in values.items():
                try:
                    self._set(key, value, expires_at)
                except EntryTooLargeError as error:
                    too_large = error

        if too_large is not None:
            raise too_large

    @override
    async def add(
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
            # state with a TTL, such as a lock: eviction spares it while it lives
            self._set(key, value, expires_at, pinned=expires_at is not None)
            return True

    @override
    async def delete(self, key: str, /) -> bool:
        with self._lock:
            if self._live(key) is None:
                return False
            self._delete(key)
            return True

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        with self._lock:
            live = {key for key in keys if self._live(key) is not None}
            for key in live:
                self._delete(key)
            return len(live)

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        with self._lock:
            matching = [key for key in self._entries if key.startswith(start)]
            live = [key for key in matching if not (but and key.startswith(but)) and self._live(key) is not None]
            for key in live:
                self._delete(key)
            return len(live)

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
            self._sieve = _Sieve()
            self._used_bytes = 0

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
            EntryTypeError: the value is not an integer.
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
                expires_at = self._expires_at(ttl)
                entry = _Entry(b"0", expires_at, pinned=expires_at is not None)

            validate_int64("memory.by", by)
            new = parse_counter("memory", entry.value) + by
            validate_int64("memory.result", new)

            self._set(key, str(new).encode(), entry.expires_at, pinned=entry.pinned)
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
            # in microseconds: (now + ttl) - now in floats may come out past ttl
            return round(entry.expires_at - self._clock(), 6)

    @override
    async def set_if_equals(
        self,
        key: str,
        value: bytes,
        new_value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        with self._lock:
            entry = self._live(key)
            if entry is None or entry.value != value:
                return False
            self._set(key, new_value, self._expires_at(ttl))
            return True

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        with self._lock:
            entry = self._live(key)
            if entry is None or entry.value != value:
                return False
            self._delete(key)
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

    @override
    async def ping(self) -> None:
        """Do nothing: memory is always reachable."""

    @override
    async def open(self) -> None:
        """Do nothing: memory needs nothing started."""

    @override
    async def close(self) -> None:
        """Do nothing: entries stay readable."""

    @override
    def __repr__(self) -> str:
        return f"{type(self).__name__}(entries={len(self._entries)}, max_entries={self._max_entries})"

    def _live_value(self, key: str) -> bytes | None:
        entry = self._live(key)
        return entry and entry.value

    def _set(
        self,
        key: str,
        value: bytes,
        expires_at: float | None,
        *,
        pinned: bool = False,
    ) -> None:
        if key in self._entries:
            self._delete(key)

        size = _size(key, value)
        if self._max_bytes is not None and size > self._max_bytes:
            raise EntryTooLargeError(size, self._max_bytes)

        self._entries[key] = _Entry(value, expires_at, pinned)
        self._sieve.add(key)

        self._used_bytes += size
        self._evict()

    def _expires_at(self, ttl: float | None) -> float | None:
        return None if ttl is None else self._clock() + ttl

    def _live(self, key: str) -> _Entry | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if _is_expired(entry, self._clock()):
            self._delete(key)
            return None

        self._sieve.mark_read(key)
        return entry

    def _delete(self, key: str) -> None:
        entry = self._entries.pop(key)
        self._used_bytes -= _size(key, entry.value)
        self._sieve.remove(key)

    def _evict(self) -> None:
        """Evict by SIEVE until the limits hold; the newest entry always fits.

        A live lock or counter is spared as a read entry is, and goes only once nothing else is left.
        """
        # shortcut: walks past the live locks and counters each time, fine while they are few; keep them apart if not
        now = self._clock()
        while len(self._entries) > self._max_entries or (
            self._max_bytes is not None and self._used_bytes > self._max_bytes
        ):
            self._delete(self._sieve.victim(functools.partial(_is_live_state, self._entries, now)))


@final
@dataclass(slots=True)
class _Entry:
    value: bytes
    expires_at: float | None
    pinned: bool = False


@final
class _Sieve:
    """The keys in the order they came, and the hand of SIEVE that picks the one to evict.

    A ring of nodes from the oldest to the newest around a node of no key, so every node has both neighbors.
    """

    __slots__ = ("_hand", "_nodes", "_ring")

    def __init__(self) -> None:
        self._ring = _Node("")
        self._nodes: dict[str, _Node] = {}
        self._hand = self._ring  # the next node it looks at: the ring itself for the oldest

    def add(self, key: str) -> None:
        """Add key as the newest."""
        node = _Node(key)
        newest = self._ring.older
        node.older = newest
        node.newer = self._ring
        newest.newer = node
        self._ring.older = node
        self._nodes[key] = node

    def remove(self, key: str) -> None:
        node = self._nodes.pop(key)
        if self._hand is node:
            self._hand = node.newer

        node.older.newer = node.newer
        node.newer.older = node.older

    def mark_read(self, key: str) -> None:
        self._nodes[key].read = True

    def victim(self, pinned: Callable[[str], bool]) -> str:
        """The key the hand stops at: the first one not read since it passed, nor pinned, nor the newest.

        Two rounds clear every mark: if only pinned keys are left, the oldest. It needs a key at least.
        """
        newest = self._ring.older
        node = self._hand
        for _ in range(2 * len(self._nodes) + 2):  # the ring counts as a step of each round
            if node is self._ring:
                node = node.newer
                continue

            if node is not newest and not node.read and not pinned(node.key):
                self._hand = node
                return node.key

            node.read = False
            node = node.newer
        return self._ring.newer.key


@final
class _Node:
    __slots__ = ("key", "newer", "older", "read")

    def __init__(self, key: str) -> None:
        self.key = key

        self.older: _Node = self
        self.newer: _Node = self
        self.read = False


def _size(key: str, value: bytes) -> int:
    return len(key.encode()) + len(value)


def _is_expired(entry: _Entry, now: float) -> bool:
    return entry.expires_at is not None and now >= entry.expires_at


def _is_live_state(entries: Mapping[str, _Entry], now: float, key: str) -> bool:
    """Whether key holds a live lock or counter, which eviction spares as a read entry is."""
    entry = entries[key]
    return entry.pinned and not _is_expired(entry, now)
