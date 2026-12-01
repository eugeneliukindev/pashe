from redis.asyncio import Redis

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.opentelemetry import OtelMetricsHook
from pashe.contrib.redis import AsyncRedisBackend, AsyncRedisPubSubBus
from pashe.options import Invalidation

metrics = OtelMetricsHook()
client = Redis.from_url("redis://localhost:6379/0")
backend = AsyncNearCacheBackend(
    AsyncMemoryBackend(max_entries=1000),
    AsyncRedisBackend(client),
    invalidation=Invalidation(AsyncRedisPubSubBus(client)),
    hooks=[metrics],  # the keys its copies answered, when it dropped every copy, and an error of its bus
)
cache = AsyncCache(backend, hooks=[metrics])
