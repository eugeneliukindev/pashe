import asyncpg

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.asyncpg import AsyncPostgresBackend, AsyncPostgresBus
from pashe.options import Invalidation


async def start() -> AsyncCache:  # when the application starts
    pool = await asyncpg.create_pool("postgresql://localhost/shop")
    backend = AsyncNearCacheBackend(
        AsyncMemoryBackend(max_entries=1000),
        AsyncPostgresBackend(pool),
        invalidation=Invalidation(AsyncPostgresBus(pool)),
    )
    return AsyncCache(backend)
