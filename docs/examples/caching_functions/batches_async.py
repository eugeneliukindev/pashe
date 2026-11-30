# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemcachedBackend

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

cache = AsyncCache(AsyncMemcachedBackend("localhost"))  # every process of every machine


@cache.batch(ttl=300, key="name:{}")  # each item under a key of its own
async def get_names(user_ids: list[int]) -> dict[int, str]:
    marks = ", ".join("?" * len(user_ids))
    users = await fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
    return {user["id"]: user["name"] for user in users}
