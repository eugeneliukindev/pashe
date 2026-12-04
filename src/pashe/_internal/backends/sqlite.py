from __future__ import annotations

import asyncio
import contextlib
import itertools
import math
import os
import sqlite3
import threading
import time
from typing import TYPE_CHECKING, Final, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.backend_sync import Backend
from pashe._internal.backends.counters import parse_counter, validate_int64
from pashe._internal.checks import parse_seconds, validate_type
from pashe.errors import BackendError, InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping, Sequence

    from pashe.options import Duration

# Every entry in one table; expires_at is a Unix time, the same for every process, NULL never
# expires. An entry is live while expires_at IS NULL OR expires_at > now. pinned marks what add and incr wrote, a lock
# or a count, which max_entries never evicts.
# WAL lets readers go on while one writes; a cache may lose its last writes on a power cut.
_SCHEMA: Final = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
CREATE TABLE IF NOT EXISTS pashe_entries (
    key TEXT PRIMARY KEY, value BLOB NOT NULL, expires_at REAL, pinned INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS pashe_entries_expiry ON pashe_entries (expires_at);
"""
# what SQLite answers when the file, not the statement, fails: locked too long, full, unreadable, not a database
_FILE_FAILURES: Final = frozenset(
    (
        sqlite3.SQLITE_BUSY,
        sqlite3.SQLITE_CANTOPEN,
        sqlite3.SQLITE_CORRUPT,
        sqlite3.SQLITE_FULL,
        sqlite3.SQLITE_IOERR,
        sqlite3.SQLITE_LOCKED,
        sqlite3.SQLITE_NOMEM,
        sqlite3.SQLITE_NOTADB,
        sqlite3.SQLITE_PERM,
        sqlite3.SQLITE_PROTOCOL,
        sqlite3.SQLITE_READONLY,
    )
)
_PRIMARY_CODE: Final = 0xFF  # an extended result code keeps its primary one in the low byte
_MAX_KEYS_PER_QUERY: Final = 900  # under 999, the fewest variables a statement of an old SQLite takes

_GET_MANY: Final = "SELECT key, value FROM pashe_entries WHERE key IN ({}) AND (expires_at IS NULL OR expires_at > ?)"
_GET_WITH_EXPIRY: Final = (
    "SELECT value, expires_at FROM pashe_entries WHERE key = ? AND (expires_at IS NULL OR expires_at > ?)"
)
_SET: Final = (
    "INSERT INTO pashe_entries VALUES (?, ?, ?, 0)"
    " ON CONFLICT (key) DO UPDATE SET value = excluded.value, expires_at = excluded.expires_at, pinned = 0"
)
_SET_PINNED: Final = (
    "INSERT INTO pashe_entries VALUES (?, ?, ?, 1)"
    " ON CONFLICT (key) DO UPDATE SET value = excluded.value, expires_at = excluded.expires_at, pinned = 1"
)
_ADD: Final = (
    "INSERT INTO pashe_entries VALUES (?, ?, ?, 1)"
    " ON CONFLICT (key) DO UPDATE SET value = excluded.value, expires_at = excluded.expires_at, pinned = 1"
    " WHERE pashe_entries.value = excluded.value"
    " OR (pashe_entries.expires_at IS NOT NULL AND pashe_entries.expires_at <= ?)"
)
# by pages, so a write after a long quiet spell does not hold the file while it deletes the whole backlog
_DELETE_EXPIRED: Final = (
    "DELETE FROM pashe_entries WHERE key IN (SELECT key FROM pashe_entries WHERE expires_at <= ? LIMIT ?)"
)
_EXPIRED_PER_WRITE: Final = 100
_COUNT_EVICTABLE: Final = "SELECT count(*) FROM pashe_entries WHERE NOT pinned"
# the entry that would expire first goes first; one with no TTL last
_EVICT: Final = (
    "DELETE FROM pashe_entries WHERE key IN"
    " (SELECT key FROM pashe_entries WHERE NOT pinned ORDER BY expires_at IS NULL, expires_at LIMIT ?)"
)
_DELETE_MANY: Final = "DELETE FROM pashe_entries WHERE key IN ({}) AND (expires_at IS NULL OR expires_at > ?)"
_DELETE: Final = "DELETE FROM pashe_entries WHERE key = ? AND (expires_at IS NULL OR expires_at > ?)"
_DELETE_IF_EQUALS: Final = (
    "DELETE FROM pashe_entries WHERE key = ? AND (expires_at IS NULL OR expires_at > ?) AND value = ?"
)
_DELETE_STARTING_WITH: Final = (
    "DELETE FROM pashe_entries WHERE substr(key, 1, ?) = ? AND (? = '' OR substr(key, 1, ?) != ?)"
    " AND (expires_at IS NULL OR expires_at > ?)"
)
_EXPIRE: Final = "UPDATE pashe_entries SET expires_at = ? WHERE key = ? AND (expires_at IS NULL OR expires_at > ?)"
_SET_IF_EQUALS: Final = (
    "UPDATE pashe_entries SET value = ?, expires_at = ?"
    " WHERE key = ? AND (expires_at IS NULL OR expires_at > ?) AND value = ?"
)
_EXPIRE_IF_EQUALS: Final = (
    "UPDATE pashe_entries SET expires_at = ? WHERE key = ? AND (expires_at IS NULL OR expires_at > ?) AND value = ?"
)


@final
class SQLiteBackend(Backend):
    """A backend in a file of SQLite: it outlives a restart, and every process on the machine shares it.

    It needs no server and no extra: sqlite3 of the standard library. Every process that opens the
    file sees the same entries, and locks, counters and rate limits hold across them, as SQLite
    writes one at a time. Expired entries are never returned; every write deletes some of them. Keep the file on
    a local disk: SQLite locks do not hold over a network file system.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import SQLiteBackend
        >>> cache = Cache(SQLiteBackend(":memory:"))
        >>> cache.close()
    """

    __slots__ = ("_clock", "_connection", "_lock", "_max_entries", "_shared_by_processes")

    def __init__(
        self,
        path: str | os.PathLike[str],
        /,
        *,
        timeout: Duration = 5,  # as sqlite3 waits; the same for both sides
        max_entries: int | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Open the file, creating it and its table if absent.

        Args:
            path: the file, such as ``"/var/cache/app.db"``; ``":memory:"`` keeps the entries in
                this object alone.
            timeout: how long a call waits while another process writes the file, seconds or a
                timedelta, 0 or more; then it raises BackendError. 5 by default, as sqlite3 waits.
            max_entries: the most entries the file stores, 1 or more: past it, a write evicts the one that would
                expire first; locks and counts stay. None by default: the file stores every live entry.
            clock: seconds of the Unix time, which every process reads alike; for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: timeout is negative, or max_entries is under 1.
            BackendError: the file cannot be opened or written.
        """
        seconds = parse_seconds("timeout", timeout, "how long a call waits for the write of another process")
        validate_type("max_entries", max_entries, int | None)
        if max_entries is not None and max_entries < 1:
            msg = f"max_entries is {max_entries}: the most entries the file stores, 1 or more, or None for no limit"
            raise InvalidOptionsError(msg)

        self._clock = clock
        self._max_entries = max_entries
        # ":memory:" and "" open a database of this connection alone, which no other process sees
        self._shared_by_processes = os.fspath(path) not in {":memory:", ""}

        self._lock = threading.Lock()
        with _translated_errors():
            self._connection = sqlite3.connect(path, timeout=seconds, isolation_level=None, check_same_thread=False)
            try:
                self._connection.executescript(_SCHEMA)
            except BaseException:
                self._connection.close()
                raise

    @property
    @override
    def shared_by_processes(self) -> bool:
        return self._shared_by_processes

    @override
    def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        found: dict[str, bytes] = {}
        with self._guarded():
            now = self._clock()
            for part in itertools.batched(dict.fromkeys(keys), _MAX_KEYS_PER_QUERY):
                query = _GET_MANY.format(", ".join("?" * len(part)))
                found.update(self._connection.execute(query, (*part, now)).fetchall())
        return [found.get(key) for key in keys]

    @override
    def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        with self._guarded(), self._transaction():
            now = self._clock()
            expires_at = _expires_at(now, ttl)
            self._connection.executemany(_SET, [(key, value, expires_at) for key, value in values.items()])
            self._connection.execute(_DELETE_EXPIRED, (now, _EXPIRED_PER_WRITE))
            self._evict()

    @override
    def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        with self._guarded(), self._transaction():
            now = self._clock()
            added = self._connection.execute(_ADD, (key, value, _expires_at(now, ttl), now)).rowcount > 0
            self._connection.execute(_DELETE_EXPIRED, (now, _EXPIRED_PER_WRITE))
            return added

    @override
    def delete(self, key: str, /) -> bool:
        with self._guarded():
            return self._connection.execute(_DELETE, (key, self._clock())).rowcount > 0

    @override
    def delete_many(self, keys: Sequence[str], /) -> int:
        deleted = 0
        with self._guarded(), self._transaction():
            now = self._clock()
            for part in itertools.batched(dict.fromkeys(keys), _MAX_KEYS_PER_QUERY):
                query = _DELETE_MANY.format(", ".join("?" * len(part)))
                deleted += self._connection.execute(query, (*part, now)).rowcount
        return deleted

    @override
    def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        with self._guarded():
            arguments = (len(start), start, but, len(but), but, self._clock())
            return self._connection.execute(_DELETE_STARTING_WITH, arguments).rowcount

    @override
    def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        validate_int64("sqlite.by", by)

        with self._guarded(), self._transaction():
            now = self._clock()
            row = self._connection.execute(_GET_WITH_EXPIRY, (key, now)).fetchone()
            value, expires_at = (b"0", _expires_at(now, ttl)) if row is None else row

            new = parse_counter("sqlite", value) + by
            validate_int64("sqlite.result", new)

            self._connection.execute(_SET_PINNED, (key, str(new).encode(), expires_at))
            self._connection.execute(_DELETE_EXPIRED, (now, _EXPIRED_PER_WRITE))
            return new

    @override
    def expire(self, key: str, ttl: float, /) -> bool:
        with self._guarded():
            now = self._clock()
            return self._connection.execute(_EXPIRE, (now + ttl, key, now)).rowcount > 0

    @override
    def ttl(self, key: str, /) -> float | None:
        with self._guarded():
            now = self._clock()
            row = self._connection.execute(_GET_WITH_EXPIRY, (key, now)).fetchone()
        if row is None:
            return None
        # in microseconds: (now + ttl) - now in floats may come out past ttl
        return math.inf if row[1] is None else round(row[1] - now, 6)

    @override
    def set_if_equals(
        self,
        key: str,
        value: bytes,
        new_value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        with self._guarded():
            now = self._clock()
            arguments = (new_value, _expires_at(now, ttl), key, now, value)
            return self._connection.execute(_SET_IF_EQUALS, arguments).rowcount > 0

    @override
    def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        with self._guarded():
            return self._connection.execute(_DELETE_IF_EQUALS, (key, self._clock(), value)).rowcount > 0

    @override
    def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        with self._guarded():
            now = self._clock()
            return self._connection.execute(_EXPIRE_IF_EQUALS, (now + ttl, key, now, value)).rowcount > 0

    @override
    def ping(self) -> None:
        with self._guarded():
            self._connection.execute("SELECT 1")

    @override
    def open(self) -> None:
        """Do nothing: the file opens when the backend is made."""

    @override
    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def _evict(self) -> None:
        """Past max_entries, the entries that would expire first go, in the transaction of the write."""
        if self._max_entries is None:
            return

        # shortcut: a count reads the whole index, a millisecond or so per 100k entries; keep a count in a row if a
        # file of millions ever needs one
        entries = self._connection.execute(_COUNT_EVICTABLE).fetchone()[0]
        if entries > self._max_entries:
            self._connection.execute(_EVICT, (entries - self._max_entries,))

    @contextlib.contextmanager
    def _guarded(self) -> Generator[None]:
        """The lock of the connection, and the errors of sqlite3 raised as those of pashe."""
        with self._lock, _translated_errors():
            yield

    @contextlib.contextmanager
    def _transaction(self) -> Generator[None]:
        """IMMEDIATE takes the write lock at once: a read and the write after it see no other writer between."""
        self._connection.execute("BEGIN IMMEDIATE")
        with self._connection:
            yield


@final
class AsyncSQLiteBackend(AsyncBackend):
    """SQLiteBackend for async code: every call runs in a thread, so a wait for the file blocks no task.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncSQLiteBackend
        >>> cache = AsyncCache(AsyncSQLiteBackend(":memory:"))
        >>> import asyncio
        >>> asyncio.run(cache.close())
    """

    __slots__ = ("_sync",)

    def __init__(
        self,
        path: str | os.PathLike[str],
        /,
        *,
        timeout: Duration = 5,  # as sqlite3 waits; the same for both sides
        max_entries: int | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Open the file, creating it and its table if absent.

        Args:
            path: the file, such as ``"/var/cache/app.db"``; ``":memory:"`` keeps the entries in
                this object alone.
            timeout: how long a call waits while another process writes the file, seconds or a
                timedelta, 0 or more; then it raises BackendError. 5 by default, as sqlite3 waits.
            max_entries: the most entries the file stores, 1 or more: past it, a write evicts the one that would
                expire first; locks and counts stay. None by default: the file stores every live entry.
            clock: seconds of the Unix time, which every process reads alike; for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: timeout is negative, or max_entries is under 1.
            BackendError: the file cannot be opened or written.
        """
        self._sync = SQLiteBackend(path, timeout=timeout, max_entries=max_entries, clock=clock)

    @property
    @override
    def shared_by_processes(self) -> bool:
        return self._sync.shared_by_processes

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        return await asyncio.to_thread(self._sync.get_many, keys)

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        await asyncio.to_thread(self._sync.set_many, values, ttl=ttl)

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return await asyncio.to_thread(self._sync.add, key, value, ttl=ttl)

    @override
    async def delete(self, key: str, /) -> bool:
        return await asyncio.to_thread(self._sync.delete, key)

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        return await asyncio.to_thread(self._sync.delete_many, keys)

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        return await asyncio.to_thread(self._sync.delete_all, start, but=but)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        return await asyncio.to_thread(self._sync.incr, key, by, ttl=ttl)

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return await asyncio.to_thread(self._sync.expire, key, ttl)

    @override
    async def ttl(self, key: str, /) -> float | None:
        return await asyncio.to_thread(self._sync.ttl, key)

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
        return await asyncio.to_thread(self._sync.set_if_equals, key, value, new_value, ttl=ttl)

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return await asyncio.to_thread(self._sync.delete_if_equals, key, value)

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        return await asyncio.to_thread(self._sync.expire_if_equals, key, value, ttl)

    @override
    async def ping(self) -> None:
        await asyncio.to_thread(self._sync.ping)

    @override
    async def open(self) -> None:
        """Do nothing: the file opens when the backend is made."""

    @override
    async def close(self) -> None:
        await asyncio.to_thread(self._sync.close)


@contextlib.contextmanager
def _translated_errors() -> Generator[None]:
    """Raise a failure of the database file as BackendError; an error of a statement is a bug, and goes up."""
    try:
        yield
    except sqlite3.DatabaseError as error:
        # an error of the sqlite3 module itself, such as one of a closed connection, has no code
        if getattr(error, "sqlite_errorcode", 0) & _PRIMARY_CODE not in _FILE_FAILURES:
            raise
        msg = f"sqlite: {error}"
        raise BackendError(msg) from error


def _expires_at(now: float, ttl: float | None) -> float | None:
    return None if ttl is None else now + ttl
