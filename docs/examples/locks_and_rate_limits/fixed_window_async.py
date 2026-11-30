# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncRateLimiter
from pashe.contrib.redis import AsyncRedisBackend
from pashe.ratelimit import FixedWindow

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
""")


async def fetch(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        db.row_factory = sqlite3.Row
        rows = await db.execute_fetchall(sql, args)
    return [dict(row) for row in rows]


# endregion

limiter = AsyncRateLimiter(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine

logins = FixedWindow(calls=3, per=60, ban_for=300)  # the 4th call bans for 5 min
same = FixedWindow.per_minute(3, ban_for=300)  # also per_second and per_hour


async def log_in(email: str) -> bool:
    await limiter.count(logins, f"login:{email}")  # RateLimitedError over the limit, or banned
    return bool(await fetch("SELECT id FROM users WHERE email = ?", email))
