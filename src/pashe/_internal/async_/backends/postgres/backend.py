from __future__ import annotations

import random
from abc import abstractmethod
from typing import TYPE_CHECKING, Any, Final, override

from pashe._internal.async_.backends.backend import AsyncScanningBackend
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.checks import validate_type
from pashe._internal.counters import validate_int64
from pashe._internal.postgres import queries
from pashe.errors import WrongTypeError

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

_CLEANUP_ROWS: Final = 1000  # a statement of milliseconds


class BaseAsyncPostgresBackend(AsyncScanningBackend):
    # What the backends of every library do alike; each runs a query through its own pool.
    __slots__ = ("_breaker", "_cleanup_chance", "_table")

    def __init__(
        self,
        *,
        table: str,
        breaker: Breaker | None,
        cleanup_chance: float = 0.001,
    ) -> None:
        """``cleanup_chance``: of a write to delete some expired entries, which Postgres itself keeps."""
        validate_type("breaker", breaker, Breaker | None)

        self._table = queries.parse_table(table)
        self._breaker = NoOpBreaker() if breaker is None else breaker
        self._cleanup_chance = cleanup_chance

    async def create_table(self) -> None:
        """Create the table of the backend, unless there is one.

        Call it when the application starts, or in a migration: no call of a cache creates it. It is an
        UNLOGGED table, so a crash of Postgres empties it, and a replica has none of it.

        Raises:
            BackendError: Postgres cannot be reached.
        """
        await self._run(queries.CREATE_TABLE)

    async def delete_expired(self) -> int:
        """Delete every entry past its queries.TTL, which no read returns.

        The backend deletes some after one write of a thousand: call it to keep the table smaller.

        Returns:
            How many it deleted.

        Raises:
            BackendError: Postgres cannot be reached.
        """
        page = len(await self._run(queries.DELETE_EXPIRED, _CLEANUP_ROWS))
        deleted = page
        while page == _CLEANUP_ROWS:
            page = len(await self._run(queries.DELETE_EXPIRED, _CLEANUP_ROWS))  # noqa: WPS476 - a page at a time
            deleted += page
        return deleted

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        if not keys:
            return []
        encoded = _encoded(keys)
        found: dict[bytes, bytes] = dict(await self._run(queries.GET_MANY, encoded))
        return [found.get(key) for key in encoded]

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if not values:
            return
        await self._run(queries.SET_MANY, _encoded(values), list(values.values()), ttl)
        await self._cleanup()

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return bool(await self._run(queries.ADD, key.encode(), value, ttl))

    @override
    async def delete(self, key: str, /) -> bool:
        return bool(await self.delete_many([key]))

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        if not keys:
            return 0
        return _live(await self._run(queries.DELETE_MANY, _encoded(keys)))

    @override
    async def delete_starting_with(self, prefix: str, /, *, sparing: str = "") -> int:
        return _live(await self._run(queries.DELETE_STARTING_WITH, prefix.encode(), sparing.encode()))

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return bool(await self._run(queries.DELETE_IF_EQUALS, key.encode(), value))

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        return bool(await self._run(queries.EXPIRE_IF_EQUALS, key.encode(), value, ttl))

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
        rows = await self._run(queries.INCR, key.encode(), by, ttl)
        if not rows:
            msg = "postgres: value is not an integer"
            raise WrongTypeError(msg)
        await self._cleanup()
        count: int = rows[0][0]
        return count

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return bool(await self._run(queries.EXPIRE, key.encode(), ttl))

    @override
    async def ttl(self, key: str, /) -> float | None:
        rows = await self._run(queries.TTL, key.encode())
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

    async def _cleanup(self) -> None:
        if random.random() < self._cleanup_chance:  # noqa: S311 - a spread, not a secret
            await self._run(queries.DELETE_EXPIRED, _CLEANUP_ROWS)


def _live(rows: list[tuple[Any, ...]]) -> int:
    """How many of the rows were live: an expired one is deleted too, and did not exist for a caller."""
    return sum(row[0] for row in rows)


def _encoded(keys: Iterable[str]) -> list[bytes]:
    return [key.encode() for key in keys]
