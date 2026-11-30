# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Load, Negative, Stale, Stampede, Store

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

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


class UserNotFoundError(LookupError):
    pass


@cache(
    ttl=60,
    key="name:{user_id}",
    stale=Stale(while_revalidate=30),  # when an old result still answers
    stampede=Stampede(jitter=0.1),  # how the callers of a key share its loads
    load=Load(max_at_once=10),  # how much a load may cost the source
    store=Store(when=lambda name: name != ""),  # which results are stored
    negative=Negative(on=(UserNotFoundError,), ttl=30),  # which errors are kept as answers
)
async def get_name(user_id: int) -> str:
    user = await fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    if user is None:
        raise UserNotFoundError(user_id)
    return user["name"]
