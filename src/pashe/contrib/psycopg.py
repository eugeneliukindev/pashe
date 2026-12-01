"""Postgres through psycopg 3: a backend, and a bus for near caches; the psycopg extra.

Both take a pool of psycopg_pool, which belongs to the application: they never open or close it.

Examples:
    A cache in the table pashe_cache, which create_table makes once:

    >>> import psycopg_pool
    >>> from pashe import Cache
    >>> from pashe.contrib.psycopg import PostgresBackend
    >>> pool = psycopg_pool.ConnectionPool("postgresql://localhost/shop", open=False)
    >>> cache = Cache(PostgresBackend(pool))
"""

from pashe.errors import MissingExtraError

try:
    import psycopg_pool  # noqa: F401  # pyright: ignore[reportUnusedImport] - first, so a missing extra fails here
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "psycopg", name=error.name) from error

from pashe._internal.async_.backends.postgres.psycopg import AsyncPostgresBackend
from pashe._internal.async_.backends.postgres.psycopg_bus import AsyncPostgresBus
from pashe._internal.sync.backends.postgres.psycopg import PostgresBackend
from pashe._internal.sync.backends.postgres.psycopg_bus import PostgresBus

__all__ = ["AsyncPostgresBackend", "AsyncPostgresBus", "PostgresBackend", "PostgresBus"]
