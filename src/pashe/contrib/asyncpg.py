# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportAttributeAccessIssue=false, reportMissingTypeStubs=false
# asyncpg has no types.
"""Postgres through asyncpg: a backend, and a bus for near caches, for async code; the asyncpg extra.

Both take a pool of asyncpg, which belongs to the application: they never close it.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, Any, final, override

from pashe._internal.async_.backends.near.bus import AsyncInvalidationBus
from pashe._internal.async_.backends.postgres.backend import BaseAsyncPostgresBackend
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.bus_messages import decode_message, encode_messages
from pashe._internal.checks import parse_positive_seconds, validate_type
from pashe._internal.postgres.errors import translated
from pashe._internal.postgres.notifications import MAX_BYTES, parse_channel
from pashe.errors import BackendError, MissingExtraError

try:
    import asyncpg  # type: ignore[import-untyped]  # it has no types
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "asyncpg", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator, Sequence

    from pashe.options import Duration

__all__ = ["AsyncPostgresBackend", "AsyncPostgresBus"]


@final
class AsyncPostgresBackend(BaseAsyncPostgresBackend):
    """A backend in a table of Postgres, through a pool of asyncpg.

    It shares the table with the backends of pashe.contrib.psycopg. Create the table once with
    create_table. The pool belongs to the application: the backend never closes it.

    Examples:
        >>> import asyncpg
        >>> from pashe.contrib.asyncpg import AsyncPostgresBackend
        >>> async def connect() -> AsyncPostgresBackend:
        ...     pool = await asyncpg.create_pool("postgresql://localhost/shop")
        ...     return AsyncPostgresBackend(pool, table="shop_cache")
    """

    __slots__ = ("_pool", "_timeout")

    def __init__(  # type: ignore[no-any-unimported]  # asyncpg has no types
        self,
        pool: asyncpg.Pool,
        /,
        *,
        table: str = "pashe_cache",
        timeout: Duration = 1,
        breaker: Breaker | None = None,
    ) -> None:
        """Create a backend over pool, which it does not close.

        Args:
            pool: a pool of asyncpg.
            table: where the entries are, with a schema or without; the caches that share entries use one.
            timeout: the most a call waits for a connection of the pool, which asyncpg does not limit, and for
                Postgres: seconds or a timedelta.
            breaker: decides whether a call may reach Postgres, such as a CircuitBreaker that skips it for a
                while after failures; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: table is not a name Postgres takes with no quotes, or timeout is not positive.
        """
        validate_type("pool", pool, asyncpg.Pool)
        timeout = parse_positive_seconds("timeout", timeout, "how long a call waits")
        super().__init__(table=table, breaker=breaker)

        self._pool = pool
        self._timeout = timeout

    @override
    async def _fetch(self, query: str, *args: object) -> list[tuple[Any, ...]]:
        with _translated_errors():
            async with asyncio.timeout(self._timeout):
                return [tuple(row) for row in await self._pool.fetch(query, *args)]


@final
class AsyncPostgresBus(AsyncInvalidationBus):
    """A near cache bus over NOTIFY of Postgres: every near cache on the channel hears every change.

    It shares the channel with the buses of pashe.contrib.psycopg. It takes one connection of the pool for
    as long as a near cache listens. A message is lost while a near cache is disconnected, so after an
    error it drops all its copies. A NOTIFY takes a lock of the whole server as it commits: under many
    writes take a bus over Redis or NATS.

    Examples:
        >>> import asyncpg
        >>> from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
        >>> from pashe.options import Invalidation
        >>> from pashe.contrib.asyncpg import AsyncPostgresBackend, AsyncPostgresBus
        >>> async def connect() -> AsyncNearCacheBackend:
        ...     pool = await asyncpg.create_pool("postgresql://localhost/shop")
        ...     return AsyncNearCacheBackend(
        ...         AsyncMemoryBackend(max_entries=1000),
        ...         AsyncPostgresBackend(pool),
        ...         invalidation=Invalidation(AsyncPostgresBus(pool)),
        ...     )
    """

    __slots__ = ("_breaker", "_channel", "_pool", "_timeout")

    def __init__(  # type: ignore[no-any-unimported]  # asyncpg has no types
        self,
        pool: asyncpg.Pool,
        /,
        *,
        channel: str = "pashe_invalidation",
        timeout: Duration = 1,
        breaker: Breaker | None = None,
    ) -> None:
        """Create a bus over pool, which it does not close.

        Args:
            pool: the pool of the backend, or another one of the same database.
            channel: the channel of NOTIFY; the near caches over the same backend use the same one.
            timeout: the most a publish waits for a connection of the pool and for Postgres, and a near cache
                until it is subscribed: seconds or a timedelta.
            breaker: decides whether a call may reach Postgres; give it the breaker of the backend
                over the same one, so both skip it together; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: channel is empty or longer than 63 bytes, or timeout is not positive.
        """
        validate_type("pool", pool, asyncpg.Pool)
        timeout = parse_positive_seconds("timeout", timeout, "how long a call waits")
        validate_type("breaker", breaker, Breaker | None)

        self._pool = pool
        self._timeout = timeout
        self._channel = parse_channel(channel)
        self._breaker = NoOpBreaker() if breaker is None else breaker

    @override
    async def publish(self, keys: Sequence[str] | None, /) -> None:
        with self._breaker.guarding(), _translated_errors():
            async with asyncio.timeout(self._timeout), self._pool.acquire() as connection:
                for message in encode_messages(keys, max_bytes=MAX_BYTES):
                    await connection.execute("SELECT pg_notify($1, $2)", self._channel, message)  # noqa: WPS476 - one connection

    @override
    async def subscribe(self) -> AsyncGenerator[list[str] | None]:
        heard = asyncio.Queue[str | None]()  # None: the connection is lost

        def on_message(_connection: object, _pid: int, _channel: str, payload: object) -> None:  # noqa: WPS430 - of one session
            heard.put_nowait(str(payload))

        def on_lost(_connection: object) -> None:  # noqa: WPS430 - as above
            heard.put_nowait(None)

        with _translated_errors():
            async with asyncio.timeout(self._timeout):
                connection = await self._pool.acquire()
            try:  # noqa: WPS229, WPS243 - whatever of subscribing fails, the connection goes back
                connection.add_termination_listener(on_lost)
                async with asyncio.timeout(self._timeout):
                    await connection.add_listener(self._channel, on_message)
                yield None
                while (message := await heard.get()) is not None:  # noqa: WPS332 - read once, where it is tested
                    yield decode_message(message)
            finally:
                # closed, as it is subscribed: the pool makes another in its place
                connection.remove_termination_listener(on_lost)
                connection.terminate()
                await self._pool.release(connection)
        msg = "postgres: the connection of the subscription is lost"
        raise BackendError(msg)


@contextlib.contextmanager
def _translated_errors() -> Generator[None]:  # noqa: WPS231, WPS238 - one answer for each error of asyncpg
    """The errors of asyncpg raised as those of pashe; an async call awaits in it."""
    try:
        yield
    except asyncpg.PostgresError as error:
        own = translated(error, error.sqlstate)
        if own is None:
            raise
        raise own from error
    except asyncpg.InterfaceError as error:
        # one class for a connection closed under the call and for a bug, such as a pool nobody awaited
        if "closed" not in str(error) and "closing" not in str(error):
            raise
        msg = f"postgres: {error}"
        raise BackendError(msg) from error
    except (OSError, TimeoutError) as error:
        # no connection, or none in time
        msg = f"postgres: {error!r}"
        raise BackendError(msg) from error
