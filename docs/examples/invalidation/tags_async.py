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


# endregion

cache = AsyncCache(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine


@cache(ttl=600, key="user:{user_id}", tags=["users", "user:{user_id}"])
async def get_name(user_id: int) -> str:
    user = await fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]


@cache(ttl=600, key="team:{team_id}", tags=["users", "team:{team_id}"])
async def list_team(team_id: int) -> list[str]:
    return [user["name"] for user in await fetch("SELECT name FROM users WHERE team = ?", team_id)]


async def rename(user_id: int, name: str) -> None:
    user = await fetch_one("UPDATE users SET name = ? WHERE id = ? RETURNING team", name, user_id)
    await cache.invalidate_tags(f"user:{user_id}", f"team:{user['team']}")
