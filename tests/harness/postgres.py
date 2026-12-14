"""Backends over Postgres that own their pools, as a test makes a backend and closes it alone."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any, override

import asyncpg  # type: ignore[import-untyped]  # it has no types
import psycopg_pool

from pashe._internal.backends.keyspace_async import AsyncKeyspaceBackend
from pashe._internal.backends.keyspace_sync import KeyspaceBackend
from pashe.contrib import asyncpg as pashe_asyncpg
from pashe.contrib import psycopg as pashe_psycopg

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable


class LazyPool(asyncpg.Pool):  # type: ignore[misc, no-any-unimported]  # asyncpg has no types
    """A pool that connects on its first query: a test makes a backend where it cannot await."""

    __slots__ = ()

    @override
    async def fetch(self, *args: Any, **kwargs: Any) -> Any:
        await self
        return await super().fetch(*args, **kwargs)  # pyright: ignore[reportUnknownVariableType] - asyncpg has no types


class LazyAsyncConnectionPool(psycopg_pool.AsyncConnectionPool[Any]):
    """As LazyPool, of psycopg."""

    @override
    @contextlib.asynccontextmanager
    async def connection(self, timeout: float | None = None) -> AsyncGenerator[Any]:
        await self.open()
        async with super().connection(timeout) as connection:
            yield connection


def postgres_backends(url: str) -> Callable[[], KeyspaceBackend]:
    """Make backends of psycopg, each over a pool of its own it closes."""

    def connect() -> KeyspaceBackend:
        pool = psycopg_pool.ConnectionPool(url, min_size=1, max_size=10, open=True)
        return _Owning(pashe_psycopg.PsycopgBackend(pool), pool)

    return connect


def async_postgres_backends(url: str) -> Callable[[], AsyncKeyspaceBackend]:
    """Make backends of psycopg over one pool, which the first of them closes: a fixture opens it before its test."""
    pool = LazyAsyncConnectionPool(url, min_size=1, max_size=10, open=False)
    pools = iter([pool])
    return lambda: _AsyncOwning(pashe_psycopg.AsyncPsycopgBackend(pool), next(pools, None))


def asyncpg_backends(url: str) -> Callable[[], AsyncKeyspaceBackend]:
    """As async_postgres_backends, of asyncpg."""
    pool = lazy_pool(url)
    pools = iter([pool])
    return lambda: _AsyncOwning(pashe_asyncpg.AsyncpgBackend(pool), next(pools, None))


def lazy_pool(url: str) -> LazyPool:
    """Return a pool of asyncpg not connected yet."""
    pool = asyncpg.create_pool(url, min_size=1)
    pool.__class__ = LazyPool  # its own signature of __init__ changes with a version
    return pool  # type: ignore[no-any-return]  # asyncpg has no types


class _Owning(KeyspaceBackend):  # type: ignore[misc]  # a test gives it what it adds
    def __init__(self, backend: pashe_psycopg.PsycopgBackend, pool: psycopg_pool.ConnectionPool[Any]) -> None:
        super().__init__(backend, "", owner="the test")
        self._pool = pool

    @override
    def close(self) -> None:
        super().close()
        self.backend.close()
        self._pool.close()


class _AsyncOwning(AsyncKeyspaceBackend):  # type: ignore[misc]  # as above
    def __init__(self, backend: Any, pool: Any) -> None:
        super().__init__(backend, "", owner="the test")
        self._pool = pool

    @override
    async def close(self) -> None:
        await super().close()
        await self.backend.close()
        if self._pool is not None:
            await self._pool.close()
