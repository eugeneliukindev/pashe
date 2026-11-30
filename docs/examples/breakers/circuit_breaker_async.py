# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib.redis import AsyncRedisBackend
from pashe.options import Fallback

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

client = redis.asyncio.Redis(
    host="127.0.0.1",
    port=1,  # nothing listens there: a Redis that is down
    socket_connect_timeout=0.1,
    socket_timeout=0.2,
    retry=Retry(NoBackoff(), retries=0),  # redis-py tries again for seconds by default
)
breaker = CircuitBreaker(failure_threshold=2, open_for=10)  # 2 failures in a row: skip Redis for 10 s
cache = AsyncCache(AsyncRedisBackend(client, breaker=breaker), fallback=Fallback(AsyncMemoryBackend()))


@cache(ttl=300, key="user:{user_id}")
async def get_user(user_id: int) -> dict:
    return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
