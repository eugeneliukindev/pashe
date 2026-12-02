"""Redis and Valkey through redis-py: backends, and buses for near caches; the redis extra.

A backend takes over its client and closes it in ``close``; the client must return bytes, so leave
``decode_responses`` off.

RedisPubSubBus sends the keys pashe changed over pub/sub, classic or sharded, as PubSubDelivery says;
both work on one node and on a cluster. A bus shares the client of a backend and never closes it.

Examples:
    A cache over Redis; a client connects on its first command:

    >>> from redis import Redis
    >>> from pashe import Cache
    >>> from pashe.contrib.redis import RedisBackend
    >>> cache = Cache(RedisBackend(Redis.from_url("redis://localhost:6379/0", socket_timeout=1)))

    The same for async code:

    >>> import redis.asyncio
    >>> from pashe import AsyncCache
    >>> from pashe.contrib.redis import AsyncRedisBackend
    >>> async_cache = AsyncCache(
    ...     AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379/0", socket_timeout=1))
    ... )

    A near cache in front of Redis: the bus tells the near caches of the other processes what this one wrote.

    >>> from pashe.backends import MemoryBackend, NearCacheBackend
    >>> from pashe.buses import Invalidation
    >>> from pashe.contrib.redis import RedisPubSubBus
    >>> client = Redis.from_url("redis://localhost:6379/0", socket_timeout=1)
    >>> backend = NearCacheBackend(
    ...     MemoryBackend(max_entries=1000),
    ...     RedisBackend(client),
    ...     local_ttl=5,
    ...     invalidation=Invalidation(RedisPubSubBus(client)),
    ... )
"""

from pashe.errors import MissingExtraError

try:
    import redis  # noqa: F401  # pyright: ignore[reportUnusedImport] - first, so a missing extra fails here
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "redis", name=error.name) from error

from pashe._internal.backends.redis.backend_async import AsyncRedisBackend
from pashe._internal.backends.redis.backend_sync import RedisBackend
from pashe._internal.backends.redis.bus_async import AsyncRedisPubSubBus
from pashe._internal.backends.redis.bus_sync import RedisPubSubBus
from pashe._internal.backends.redis.pubsub_base import PubSubDelivery

__all__ = [
    "AsyncRedisBackend",
    "AsyncRedisPubSubBus",
    "PubSubDelivery",
    "RedisBackend",
    "RedisPubSubBus",
]
