# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import NotFoundError
from pashe.hooks import ErrorEvent, Hook
from pashe.options import NotFound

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


class Errors(Hook):
    def on_error(self, event: ErrorEvent) -> None:
        print(event.operation.value, event.error)  # your logs and metrics


cache = AsyncCache(AsyncMemoryBackend(), hooks=[Errors()])  # hears of every error that is worked around


@cache(ttl=60, key="name:{user_id}", not_found=NotFound(ttl=30, on=LookupError))
async def get_name(user_id: int) -> str:
    users = await fetch("SELECT name FROM users WHERE id = ?", user_id)
    if not users:
        raise LookupError(user_id)
    return users[0]["name"]


async def show_name(user_id: int) -> str:
    try:
        return await get_name(user_id)
    except NotFoundError:  # an answer: there's no such user
        return "nobody"
