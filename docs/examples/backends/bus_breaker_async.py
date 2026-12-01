import redis.asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib.redis import AsyncRedisBackend, AsyncRedisPubSubBus
from pashe.options import Invalidation

client = redis.asyncio.Redis.from_url("redis://localhost:6379")
breaker = CircuitBreaker()
backend = AsyncNearCacheBackend(
    AsyncMemoryBackend(max_entries=1000),
    AsyncRedisBackend(client, breaker=breaker),
    invalidation=Invalidation(AsyncRedisPubSubBus(client, breaker=breaker)),  # the same one
)
cache = AsyncCache(backend)
