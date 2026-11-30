# region imports and a database
import asyncio
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend
from pashe.options import Stampede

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


# endregion

cache = AsyncCache(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine


@cache(ttl=60, key="price:{product}", stampede=Stampede(lock_for=5))
async def get_price(product: str) -> int:
    await asyncio.sleep(0.5)  # a slow query
    row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]
