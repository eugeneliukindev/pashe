# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncLocks
from pashe.backends import AsyncSQLiteBackend

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, total INTEGER, status TEXT);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 40, 'done'), (2, 'bob@example.com', 25, 'pending');
    CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, total INTEGER, fence INTEGER);
    INSERT OR REPLACE INTO reports VALUES (1, 0, 0);
""")


async def fetch(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        db.row_factory = sqlite3.Row
        rows = await db.execute_fetchall(sql, args)
    return [dict(row) for row in rows]


async def fetch_one(sql, *args):
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


async def execute(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        cursor = await db.execute(sql, args)
    return cursor.rowcount


# endregion

locks = AsyncLocks(AsyncSQLiteBackend("cache.db"))  # every process of this machine


async def build_report() -> bool:
    async with locks.lock("report", ttl=30) as lock:
        row = await fetch_one("SELECT sum(total) AS total FROM orders")
        fence = await lock.fence()  # greater than the fence of every holder before
        # a holder that lost the lock has a lower fence: its write changes nothing
        saved = await execute(
            "UPDATE reports SET total = ?, fence = ? WHERE id = 1 AND fence < ?", row["total"], fence, fence
        )
    return saved == 1
