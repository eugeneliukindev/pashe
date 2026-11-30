# region imports and a database
import asyncio
import sqlite3

import aiosqlite

from pashe import AsyncLocks
from pashe.backends import AsyncSQLiteBackend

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


@locks.locked(ttl=30, key="report:{status}")  # every call under the lock of its key
async def build_report(status: str) -> int:
    row = await fetch_one("SELECT sum(total) AS total FROM orders WHERE status = ?", status)
    await asyncio.sleep(0.5)  # a slow report
    return row["total"]
