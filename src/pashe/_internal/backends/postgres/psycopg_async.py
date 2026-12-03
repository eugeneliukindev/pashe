from __future__ import annotations

from typing import TYPE_CHECKING, Any, final, override

from psycopg import AsyncRawCursor
from psycopg.rows import tuple_row
from psycopg_pool import AsyncConnectionPool

from pashe._internal.backends.postgres.backend_async import AsyncBasePostgresBackend
from pashe._internal.backends.postgres.psycopg_base import translated_errors
from pashe._internal.checks import validate_type

if TYPE_CHECKING:
    from pashe._internal.backends.postgres.backend_base import Row
    from pashe._internal.breakers import Breaker


@final
class AsyncPsycopgBackend(AsyncBasePostgresBackend):
    """A backend in a table of Postgres, through a pool of psycopg 3.

    It shares the table with the backends of pashe.contrib.asyncpg. Create the table once with
    create_table. The pool belongs to the application: the backend never opens or closes it.

    Examples:
        The pool connects when it is opened, so the backend is made without a server:

        >>> import psycopg_pool
        >>> from pashe.contrib.psycopg import AsyncPsycopgBackend
        >>> pool = psycopg_pool.AsyncConnectionPool("postgresql://localhost/shop", open=False)
        >>> backend = AsyncPsycopgBackend(pool, table="shop_cache")
    """

    __slots__ = ("_pool",)

    def __init__(
        self,
        pool: AsyncConnectionPool[Any],
        /,
        *,
        table: str = "pashe_cache",
        breaker: Breaker | None = None,
    ) -> None:
        """Create a backend over pool, which it does not close.

        Args:
            pool: a pool of psycopg_pool of the side of the backend. Give its connections a
                statement_timeout, as a query with none may hang a call.
            table: where the entries are, with a schema or without; the caches that share entries use one.
            breaker: decides whether a call may reach Postgres, such as a CircuitBreaker that skips it for a
                while after failures; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: table is not a name Postgres takes with no quotes.
        """
        super().__init__(table=table, breaker=breaker)

        validate_type("pool", pool, AsyncConnectionPool)

        self._pool = pool

    @override
    async def _fetch(self, query: str, *args: object) -> list[Row]:
        with translated_errors():
            async with self._pool.connection() as connection:
                # tuples and bytes, whatever the pool gives its connections
                cursor = AsyncRawCursor(connection, row_factory=tuple_row)
                await cursor.execute(query.encode(), args, binary=True)
                return [] if cursor.description is None else await cursor.fetchall()
