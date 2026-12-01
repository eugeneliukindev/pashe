import nats
import redis.asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.nats import AsyncNATSBus
from pashe.contrib.redis import AsyncRedisBackend
from pashe.options import Invalidation


async def start() -> AsyncCache:  # when the application starts
    client = await nats.connect("nats://localhost:4222")
    backend = AsyncNearCacheBackend(
        AsyncMemoryBackend(max_entries=1000),
        AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379")),
        invalidation=Invalidation(AsyncNATSBus(client)),
    )
    return AsyncCache(backend)
