# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, total INTEGER, status TEXT);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 40, 'done'), (2, 'bob@example.com', 25, 'pending');
""")


async def fetch(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        db.row_factory = sqlite3.Row
        rows = await db.execute_fetchall(sql, args)
    return [dict(row) for row in rows]


async def execute(sql, *args):
    await fetch(sql, *args)


# endregion

cache = AsyncCache(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379")),
    hmac_key="a secret of sixteen bytes or more",
)  # every process of every machine


@cache(ttl=300, key="orders:{email:hmac}", tags=["orders:{email:hmac}"])  # no email in Redis
async def list_orders(email: str) -> list[int]:
    return [order["total"] for order in await fetch("SELECT total FROM orders WHERE email = ?", email)]


async def place_order(email: str, total: int) -> None:
    await execute("INSERT INTO orders (email, total, status) VALUES (?, ?, 'new')", email, total)
    await cache.invalidate_tags(cache.format("orders:{email:hmac}", email=email))
