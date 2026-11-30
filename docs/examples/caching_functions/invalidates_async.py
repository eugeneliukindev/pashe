# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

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


async def fetch_one(sql, *args):
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


async def execute(sql, *args):
    await fetch(sql, *args)


# endregion

cache = AsyncCache(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine


@cache(ttl=300, key="user:{user_id}", tags=["user:{user_id}"])
async def get_user(user_id: int) -> dict:
    return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)


@cache.invalidates(tags=["user:{user_id}"])  # after every call, even one that raised
async def rename(user_id: int, name: str) -> None:
    await execute("UPDATE users SET name = ? WHERE id = ?", name, user_id)
