# region imports and a database
import asyncio
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend
from pashe.options import Load, Stale, Stampede

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, total INTEGER, status TEXT);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 40, 'done'), (2, 'bob@example.com', 25, 'pending');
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


@cache(
    ttl=60,
    key="report:{status}",
    stale=Stale(while_revalidate=600),  # the old report answers at once while a new one is built
    stampede=Stampede(lock_for=30),  # one process builds it, the others wait for it
    load=Load(max_at_once=2),  # at most two reports build at once in a process
)
async def get_report(status: str) -> int:
    await asyncio.sleep(0.5)  # seconds, on a real database
    row = await fetch_one("SELECT sum(total) AS total FROM orders WHERE status = ?", status)
    return row["total"]
