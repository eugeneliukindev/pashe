from __future__ import annotations

from typing import TYPE_CHECKING, Any, final, override

from psycopg import sql
from psycopg_pool import AsyncConnectionPool

from pashe._internal.backends.postgres.bus_base import MAX_BYTES, NOTIFY, parse_channel
from pashe._internal.backends.postgres.psycopg_base import translated_errors
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.buses.bus_async import AsyncInvalidationBus
from pashe._internal.buses.messages import IDLE_SECONDS, decode_message, encode_messages
from pashe._internal.checks import validate_type

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence


@final
class AsyncPsycopgBus(AsyncInvalidationBus):
    """A near cache bus over NOTIFY of Postgres: every near cache on the channel hears every change.

    It takes one connection of the pool for as long as a near cache is subscribed. A message is lost while
    a near cache is disconnected, so after an error it drops all its copies. A NOTIFY takes a lock of the
    whole server as it commits: under many writes take a bus over Redis or NATS.

    Examples:
        >>> import psycopg_pool
        >>> from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
        >>> from pashe._internal.buses.invalidation import Invalidation
        >>> from pashe.contrib.psycopg import AsyncPsycopgBackend, AsyncPsycopgBus
        >>> pool = psycopg_pool.AsyncConnectionPool("postgresql://localhost/shop", open=False)
        >>> backend = AsyncNearCacheBackend(
        ...     AsyncMemoryBackend(max_entries=1000),
        ...     AsyncPsycopgBackend(pool),
        ...     invalidation=Invalidation(AsyncPsycopgBus(pool)),
        ... )
    """

    __slots__ = ("_breaker", "_channel", "_pool")

    def __init__(
        self,
        pool: AsyncConnectionPool[Any],
        /,
        *,
        channel: str = "pashe_invalidation",
        breaker: Breaker | None = None,
    ) -> None:
        """Create a bus over pool, which it does not close.

        Args:
            pool: the pool of the backend, or another one of the same database.
            channel: the channel of NOTIFY; the near caches over the same backend use the same one.
            breaker: decides whether a call may reach Postgres; give it the breaker of the backend
                over the same one, so both skip it together; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: channel is empty or longer than 63 bytes.
        """
        validate_type("pool", pool, AsyncConnectionPool)

        self._pool = pool
        self._channel = parse_channel(channel)
        self._breaker = NoOpBreaker() if breaker is None else breaker

    @override
    async def publish(self, keys: Sequence[str] | None, /) -> None:
        with self._breaker.guarding(), translated_errors():
            async with self._pool.connection() as connection:
                for message in encode_messages(keys, max_bytes=MAX_BYTES):
                    await connection.execute(NOTIFY, (self._channel, message))  # noqa: WPS476 - one connection

    @override
    async def subscribe(self) -> AsyncGenerator[list[str] | None]:
        with translated_errors():
            connection = await self._pool.getconn()
            try:  # noqa: WPS229 - whatever of subscribing fails, the connection goes back
                await connection.set_autocommit(True)
                await connection.execute(sql.SQL("LISTEN {}").format(sql.Identifier(self._channel)))
                yield None
                while True:  # noqa: WPS457 - a stream of changes never ends; closing it ends the session
                    async for notification in connection.notifies(timeout=IDLE_SECONDS):
                        yield decode_message(notification.payload)  # noqa: WPS220 - one session, read top down
                    yield []
            finally:
                # closed, as it is subscribed: the pool makes another in its place
                try:  # noqa: WPS505 - the slot goes back to the pool even when the close fails
                    await connection.close()
                finally:
                    await self._pool.putconn(connection)
