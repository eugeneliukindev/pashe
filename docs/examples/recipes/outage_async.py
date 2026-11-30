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
from pashe.hooks import LoggingHook
from pashe.options import Fallback

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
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
cache = AsyncCache(
    AsyncRedisBackend(client, breaker=CircuitBreaker(failure_threshold=5, open_for=10)),  # then skip Redis for 10 s
    prefix="shop:",
    hooks=[LoggingHook()],  # a Redis that is down raises nothing: log it
    fallback=Fallback(AsyncMemoryBackend(max_entries=1000), ttl=30),  # answers while Redis is down
)


@cache(ttl=60, key="price:{product}")
async def get_price(product: str) -> int:
    row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]
