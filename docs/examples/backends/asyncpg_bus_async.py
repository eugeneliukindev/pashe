import asyncpg

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.asyncpg import AsyncpgBackend, AsyncpgBus
from pashe.buses import Invalidation


async def start() -> AsyncCache:  # when the application starts
    pool = await asyncpg.create_pool("postgresql://localhost/shop")
    backend = AsyncNearCacheBackend(
        AsyncMemoryBackend(max_entries=1000),
        AsyncpgBackend(pool),
        invalidation=Invalidation(AsyncpgBus(pool)),
    )
    return AsyncCache(backend)
