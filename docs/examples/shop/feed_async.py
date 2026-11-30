# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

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


# endregion

cache = AsyncCache(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine


@cache.batch(ttl=300, key="price:{}")
async def get_prices(names: list[str]) -> dict[str, int]:
    marks = ", ".join("?" * len(names))
    products = await fetch(f"SELECT name, price FROM products WHERE name IN ({marks})", *names)
    return {product["name"]: product["price"] for product in products}
