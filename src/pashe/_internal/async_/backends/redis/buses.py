# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
# pyright: reportUnusedImport=false
# The sync side keeps the import of redis.asyncio, which it does not use; ruff checks unused imports.
from __future__ import annotations

from typing import TYPE_CHECKING, assert_never, final, override

# The classes of redis-py by their full names, as a reader of the docs finds them. The sync side keeps
# this import too: redis loads its asyncio package whatever is imported.
import redis.asyncio.cluster  # noqa: WPS301 - it names redis.asyncio and its cluster too

from pashe._internal.async_.backends.near.bus import AsyncInvalidationBus
from pashe._internal.async_.backends.redis.listeners import aclassic_changes, asharded_changes
from pashe._internal.backoff import Backoff
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.checks import validate_type
from pashe._internal.redis.clients import translated_errors
from pashe._internal.redis.messages import encode_message
from pashe._internal.redis.pubsub import PubSubDelivery
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence

    from pashe._internal.redis.clients import AsyncClient

_DEFAULT_CHANNEL = "pashe:invalidation"


@final
class AsyncRedisPubSubBus(AsyncInvalidationBus):
    """A near cache bus over Redis pub/sub: every near cache on the channel hears every change.

    It works with Redis, Valkey and a Redis Cluster; the client of a cluster needs pub/sub, which
    redis-py gives the async one from version 8. A message is lost while a near cache is
    disconnected, so after an error it drops all its copies. On a cluster, PubSubDelivery.SHARDED
    keeps the messages on the nodes of one slot instead of sending each to every node; a move of
    that slot drops every copy too.

    Examples:
        The bus shares the client and the breaker of the backend, so both skip a Redis that is down:

        >>> import redis
        >>> from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
        >>> from pashe.breakers import CircuitBreaker
        >>> from pashe.contrib.redis import AsyncRedisBackend, AsyncRedisPubSubBus, PubSubDelivery
        >>> client = redis.asyncio.Redis.from_url("redis://localhost:6379/0", socket_timeout=1)
        >>> breaker = CircuitBreaker()
        >>> backend = AsyncNearCacheBackend(
        ...     AsyncMemoryBackend(max_entries=1000),
        ...     AsyncRedisBackend(client, breaker=breaker),
        ...     bus=AsyncRedisPubSubBus(client, delivery=PubSubDelivery.SHARDED, breaker=breaker),
        ... )
    """

    __slots__ = ("_breaker", "_channel", "_client", "_reconnect", "_send", "_subscribe")

    def __init__(
        self,
        client: redis.asyncio.Redis | redis.asyncio.cluster.RedisCluster,
        /,
        *,
        channel: str = _DEFAULT_CHANNEL,
        delivery: PubSubDelivery = PubSubDelivery.CLASSIC,
        reconnect: Backoff = Backoff(),
        breaker: Breaker | None = None,
    ) -> None:
        """Create a bus over client, which it does not close.

        Args:
            client: the client of the backend, or another one of the same Redis.
            channel: the pub/sub channel; the near caches over the same backend use the same one.
            delivery: how messages travel; the near caches on one channel use the same one.
                SHARDED needs Redis or Valkey 7: an older one refuses SPUBLISH, which a write then
                raises as the ResponseError of redis-py.
            reconnect: how long the near cache waits before it listens again after Redis failed; while
                it waits, it hears no change, so it reads Redis past its copies. Backoff(), from 1 to
                30 seconds, by default.
            breaker: decides whether a call may reach Redis; give it the breaker of the backend
                over the same Redis, so both skip it together; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: client has no pub/sub, as the async RedisCluster of redis-py before 8.

        """
        validate_type("client", client, redis.asyncio.Redis | redis.asyncio.cluster.RedisCluster)
        # what every write would raise, at once: AttributeError of publish
        if not hasattr(client, "pubsub"):
            msg = "client has no pub/sub, as a RedisCluster of redis-py before 8: take redis-py 8 or later"
            raise InvalidOptionsError(msg)
        validate_type("channel", channel, str)
        validate_type("delivery", delivery, PubSubDelivery)
        validate_type("reconnect", reconnect, Backoff)
        validate_type("breaker", breaker, Breaker | None)

        self._client = client
        self._channel = channel
        self._reconnect = reconnect
        self._breaker = NoOpBreaker() if breaker is None else breaker

        # the one place a delivery is told apart: a new one fails the type checkers here, until it is handled
        self._send: Callable[[str, str], Awaitable[object]]
        self._subscribe: Callable[[AsyncClient, str, Backoff], AsyncGenerator[list[str] | None]]
        match delivery:
            case PubSubDelivery.CLASSIC:
                self._send = client.publish
                self._subscribe = aclassic_changes
            case PubSubDelivery.SHARDED:
                self._send = client.spublish
                self._subscribe = asharded_changes
            case _:
                assert_never(delivery)

    @override
    async def publish(self, keys: Sequence[str] | None, /) -> None:
        message = encode_message(keys)
        with self._breaker.guarding(), translated_errors():
            await self._send(self._channel, message)

    @override
    def subscribe(self) -> AsyncGenerator[list[str] | None]:
        return self._subscribe(self._client, self._channel, self._reconnect)
