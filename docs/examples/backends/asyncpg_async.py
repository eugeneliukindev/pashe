import asyncpg

from pashe import AsyncCache
from pashe.contrib.asyncpg import AsyncPostgresBackend


async def start() -> AsyncCache:  # when the application starts
    pool = await asyncpg.create_pool("postgresql://localhost/shop")
    backend = AsyncPostgresBackend(pool)
    await backend.create_table()
    return AsyncCache(backend)
