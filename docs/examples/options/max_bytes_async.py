# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Store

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

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache(ttl=60, key="names:{limit}", store=Store(max_bytes=10))  # 10 bytes of JSON
async def list_names(limit: int) -> list[str]:
    return [user["name"] for user in await fetch("SELECT name FROM users ORDER BY id LIMIT ?", limit)]
