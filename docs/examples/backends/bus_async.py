import redis.asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.redis import AsyncRedisBackend, AsyncRedisPubSubBus
from pashe.options import Invalidation

client = redis.asyncio.Redis.from_url("redis://localhost:6379")
backend = AsyncNearCacheBackend(
    AsyncMemoryBackend(max_entries=1000),  # the copies of this process
    AsyncRedisBackend(client),  # the entries of every process
    invalidation=Invalidation(AsyncRedisPubSubBus(client)),  # tells every process which keys changed
)
cache = AsyncCache(backend)
