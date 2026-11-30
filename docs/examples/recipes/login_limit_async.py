# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncRateLimiter
from pashe.contrib.redis import AsyncRedisBackend
from pashe.errors import RateLimitedError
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

attempts = FixedWindow(calls=3, per=900, ban_for=3600)  # 3 attempts in 15 minutes, then an hour of ban


async def log_in(email: str, name: str) -> str:
    try:
        await limiter.count(attempts, f"login:{email}", fail_open=False)  # a failing backend refuses too
    except RateLimitedError:
        return "try again later"
    users = await fetch("SELECT id FROM users WHERE email = ? AND name = ?", email, name)
    return "welcome" if users else "wrong"
