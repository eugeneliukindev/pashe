from __future__ import annotations

import random
from abc import abstractmethod
from typing import TYPE_CHECKING, Any, Final, override

from pashe._internal.backends.backend_async import AsyncScanningBackend
from pashe._internal.backends.counters import validate_int64
from pashe._internal.backends.postgres import backend_base
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe.errors import EntryTypeError

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

_EXPIRED_PER_DELETE: Final = 1000  # a statement of milliseconds
# a chance per row written: on average a cleanup deletes as many rows as the writes made
_DELETE_EXPIRED_CHANCE: Final = 1 / _EXPIRED_PER_DELETE


class AsyncBasePostgresBackend(AsyncScanningBackend):
    # What the backends of every library do alike; each runs a query through its own pool.
    __slots__ = ("_breaker", "_table")

    def __init__(
        self,
        *,
        table: str,
        breaker: Breaker | None,
    ) -> None:

        self._table = backend_base.parse_table(table)
        self._breaker = NoOpBreaker() if breaker is None else breaker

    async def create_table(self) -> None:
        """Create the table of the backend, unless there is one.

        Call it when the application starts, or in a migration: no call of a cache creates it. It is an
        UNLOGGED table, so a crash of Postgres empties it, and a replica has none of it.

        Raises:
            BackendError: Postgres cannot be reached.
        """
        await self._run(backend_base.CREATE_TABLE)

    async def delete_expired(self) -> int:
        """Delete every entry past its backend_base.TTL, which no read returns.

        A write deletes some by a chance that grows with the rows it wrote: call it to keep the table smaller.

        Returns:
            How many it deleted.

        Raises:
            BackendError: Postgres cannot be reached.
        """
        deleted_now = len(await self._run(backend_base.DELETE_EXPIRED, _EXPIRED_PER_DELETE))
        deleted = deleted_now
        while deleted_now == _EXPIRED_PER_DELETE:
            deleted_now = len(await self._run(backend_base.DELETE_EXPIRED, _EXPIRED_PER_DELETE))  # noqa: WPS476 - a batch at a time
            deleted += deleted_now
        return deleted

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        if not keys:
            return []
        encoded = _encoded(keys)
        found: dict[bytes, bytes] = dict(await self._run(backend_base.GET_MANY, encoded))
        return [found.get(key) for key in encoded]

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if not values:
            return
        await self._run(backend_base.SET_MANY, _encoded(values), list(values.values()), ttl)
        await self._delete_some_expired(len(values))

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        added = bool(await self._run(backend_base.ADD, key.encode(), value, ttl))
        await self._delete_some_expired(1)
        return added

    @override
    async def delete(self, key: str, /) -> bool:
        return bool(await self.delete_many([key]))

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        if not keys:
            return 0
        return _live(await self._run(backend_base.DELETE_MANY, _encoded(keys)))

    @override
    async def delete_starting_with(self, prefix: str, /, *, sparing: str = "") -> int:
        return _live(await self._run(backend_base.DELETE_STARTING_WITH, prefix.encode(), sparing.encode()))

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return bool(await self._run(backend_base.DELETE_IF_EQUALS, key.encode(), value))

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        return bool(await self._run(backend_base.EXPIRE_IF_EQUALS, key.encode(), value, ttl))

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        validate_int64("postgres.by", by)
        rows = await self._run(backend_base.INCR, key.encode(), by, ttl)
        if not rows:
            msg = "postgres: value is not an integer"
            raise EntryTypeError(msg)
        await self._delete_some_expired(1)
        count: int = rows[0][0]
        return count

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return bool(await self._run(backend_base.EXPIRE, key.encode(), ttl))

    @override
    async def ttl(self, key: str, /) -> float | None:
        rows = await self._run(backend_base.TTL, key.encode())
        return rows[0][0] if rows else None

    @override
    async def ping(self) -> None:
        await self._run("SELECT 1")

    @override
    async def aclose(self) -> None:
        """Close nothing: the pool belongs to whoever made it."""

    @abstractmethod
    async def _fetch(self, query: str, *args: object) -> list[tuple[Any, ...]]:
        """The rows of query, none for a statement that has none; the errors of the library as those of pashe."""
        raise NotImplementedError

    async def _run(self, query: str, *args: object) -> list[tuple[Any, ...]]:
        with self._breaker.guarding():
            return await self._fetch(query.format(table=self._table), *args)

    async def _delete_some_expired(self, rows_written: int) -> None:
        """Postgres keeps an expired row: a write deletes some, so no table grows faster than it shrinks."""
        if random.random() < rows_written * _DELETE_EXPIRED_CHANCE:  # noqa: S311 - a spread, not a secret
            await self._run(backend_base.DELETE_EXPIRED, _EXPIRED_PER_DELETE)


def _live(rows: list[tuple[Any, ...]]) -> int:
    """How many of the rows were live: an expired one is deleted too, and did not exist for a caller."""
    return sum(row[0] for row in rows)


def _encoded(keys: Iterable[str]) -> list[bytes]:
    return [key.encode() for key in keys]
