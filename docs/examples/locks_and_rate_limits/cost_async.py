# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncRateLimiter
from pashe.contrib.redis import AsyncRedisBackend
from pashe.ratelimit import SlidingWindow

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

limiter = AsyncRateLimiter(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine

searches = SlidingWindow.per_minute(8)


async def search(user: str, text: str, *, everywhere: bool) -> int:
    await limiter.count(searches, f"user:{user}", cost=5 if everywhere else 1)  # everywhere: five calls
    row = await fetch_one("SELECT count(*) AS found FROM products WHERE name LIKE ?", f"%{text}%")
    return row["found"]
