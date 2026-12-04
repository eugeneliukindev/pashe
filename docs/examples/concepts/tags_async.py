# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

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

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache(ttl=600, key="user:{user_id}", tags=["user:{user_id}"])
async def get_name(user_id: int) -> str:
    user = await fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]


@cache(ttl=600, key="team:{team_id}", tags=["team:{team_id}"])
async def list_team(team_id: int) -> list[str]:
    return [user["name"] for user in await fetch("SELECT name FROM users WHERE team = ? ORDER BY id", team_id)]


async def rename(user_id: int, team_id: int, name: str) -> None:
    await execute("UPDATE users SET name = ? WHERE id = ?", name, user_id)
    await cache.invalidate_tags(f"user:{user_id}", f"team:{team_id}")  # both, and whatever else carries these tags
