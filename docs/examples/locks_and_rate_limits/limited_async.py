# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncRateLimiter
from pashe.backends import AsyncSQLiteBackend
from pashe.ratelimit import SlidingWindow

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, status TEXT, total INTEGER);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 'done', 40), (2, 'bob@example.com', 'pending', 25);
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

limiter = AsyncRateLimiter(AsyncSQLiteBackend("limits.db"))  # every process of this machine


@limiter.limited(SlidingWindow.per_minute(2), key="report:{user}")  # every call of the function
async def build_report(user: str) -> int:
    row = await fetch_one("SELECT sum(total) AS total FROM orders")
    return row["total"]
