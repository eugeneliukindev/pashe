# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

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
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379")), prefix="shop:"
)  # every process of every machine


@cache(ttl=3600, key="report:{status}")
async def get_report(status: str) -> int:
    row = await fetch_one("SELECT sum(total) AS total FROM orders WHERE status = ?", status)
    return row["total"]


async def after_a_fix_of_the_report() -> None:
    await get_report.invalidate_all()  # every report is a miss now, whatever its status


async def free_the_space() -> int:
    return await cache.delete_all(starting_with="report:")  # the keys go now; locks and limits stay
