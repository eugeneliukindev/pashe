import asyncpg

from pashe import AsyncCache
from pashe.contrib.asyncpg import AsyncpgBackend


async def start() -> AsyncCache:  # when the application starts
    pool = await asyncpg.create_pool("postgresql://localhost/shop")
    backend = AsyncpgBackend(pool)
    await backend.create_table()
    return AsyncCache(backend)
