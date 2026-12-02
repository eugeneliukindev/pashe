# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.redis import AsyncRedisBackend, AsyncRedisPubSubBus
from pashe.options import Fallback
from pashe.buses import Invalidation

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
""")


async def fetch(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        db.row_factory = sqlite3.Row
        rows = await db.execute_fetchall(sql, args)
    return [dict(row) for row in rows]


async def fetch_one(sql, *args):
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


async def execute(sql, *args):
    await fetch(sql, *args)


# endregion

client = redis.asyncio.Redis.from_url("redis://localhost:6379")
cache = AsyncCache(
    AsyncNearCacheBackend(
        AsyncMemoryBackend(max_entries=10_000),  # hot entries in the memory of the worker
        AsyncRedisBackend(client),  # every worker of every server
        local_ttl=5,
        # a write through pashe drops the copies of the other workers
        invalidation=Invalidation(AsyncRedisPubSubBus(client)),
    ),
    fallback=Fallback(AsyncMemoryBackend(max_entries=1_000), ttl=30),  # answers while Redis is down
)


@cache(ttl=300, key="price:{product}", tags=["price:{product}"])
async def get_price(product: str) -> int:
    row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]


async def set_price(product: str, price: int) -> None:
    await execute("UPDATE products SET price = ? WHERE name = ?", price, product)
    await get_price.delete(product)
