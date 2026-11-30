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


@locks.locked(ttl=60, key="export", max_holders=2)  # at most two exports at once, in every process
async def export(status: str) -> int:
    row = await fetch_one("SELECT count(*) AS found FROM orders WHERE status = ?", status)
    await asyncio.sleep(0.5)  # a slow export
    return row["found"]


async def export_by_hand() -> int:
    async with locks.lock("export", ttl=60, max_holders=2):  # the same for a block
        row = await fetch_one("SELECT count(*) AS found FROM orders")
    return row["found"]
