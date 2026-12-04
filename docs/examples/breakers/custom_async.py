# region imports and a database
import sqlite3

import aiosqlite

import redis.asyncio

from pashe import AsyncCache
from pashe.breakers import Breaker
from pashe.contrib.redis import AsyncRedisBackend
from pashe.errors import CircuitOpenError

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


class SwitchBreaker(Breaker):
    def __init__(self):
        self.off = False

    def before_call(self):
        if self.off:
            raise CircuitOpenError(0)  # it skips Redis: no failure opened it

    def on_success(self):
        pass

    def on_failure(self):
        pass

    def on_cancel(self):
        pass


switch = SwitchBreaker()
cache = AsyncCache(AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"), breaker=switch))


@cache(ttl=60, key="name:{user_id}")
async def get_name(user_id: int) -> str:
    user = await fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]
