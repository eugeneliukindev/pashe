"""Postgres through psycopg 3: a backend, and a bus for near caches; the psycopg extra.

Both take a pool of psycopg_pool, which belongs to the application: they never open or close it.

Examples:
    A cache in the table pashe_cache, which create_table makes once:

    >>> import psycopg_pool
    >>> from pashe import Cache
    >>> from pashe.contrib.psycopg import PsycopgBackend
    >>> pool = psycopg_pool.ConnectionPool("postgresql://localhost/shop", open=False)
    >>> cache = Cache(PsycopgBackend(pool))
"""

from pashe.errors import MissingExtraError

try:
    import psycopg_pool  # noqa: F401  # pyright: ignore[reportUnusedImport] - first, so a missing extra fails here
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "psycopg", name=error.name) from error

from pashe._internal.backends.postgres.bus_async import AsyncPsycopgBus
from pashe._internal.backends.postgres.bus_sync import PsycopgBus
from pashe._internal.backends.postgres.psycopg_async import AsyncPsycopgBackend
from pashe._internal.backends.postgres.psycopg_sync import PsycopgBackend

__all__ = ["AsyncPsycopgBackend", "AsyncPsycopgBus", "PsycopgBackend", "PsycopgBus"]
