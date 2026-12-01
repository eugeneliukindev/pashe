import asyncio

import redis.asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.buses import AsyncInvalidationBus
from pashe.contrib.redis import AsyncRedisBackend
from pashe.options import Invalidation


class MyBus(AsyncInvalidationBus):
    def __init__(self):
        self.messages = asyncio.Queue()  # your transport: NATS, Kafka

    async def publish(self, keys, /):
        await self.messages.put(None if keys is None else list(keys))  # None: every key

    async def subscribe(self):
        yield None  # what came before was not heard: drop every copy
        while True:
            yield await self.messages.get()


client = redis.asyncio.Redis.from_url("redis://localhost:6379")
backend = AsyncNearCacheBackend(
    AsyncMemoryBackend(max_entries=1000),
    AsyncRedisBackend(client),
    invalidation=Invalidation(MyBus()),
)
cache = AsyncCache(backend)
