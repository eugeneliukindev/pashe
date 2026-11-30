# region imports and a database
import asyncio
import sqlite3

import aiosqlite

from pashe import AsyncLocks
from pashe.backends import AsyncSQLiteBackend
from pashe.errors import LockTimeoutError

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

locks = AsyncLocks(AsyncSQLiteBackend("cache.db"))  # every process of this machine


async def build_report() -> str:
    try:
        async with locks.lock("report", ttl=30, timeout=0.2):  # wait at most 0.2 seconds
            row = await fetch_one("SELECT sum(total) AS total FROM orders")
            await asyncio.sleep(1)  # a slow report
    except LockTimeoutError:
        return "someone else builds it"
    return f"sold for {row['total']}"
