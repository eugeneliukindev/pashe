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


# endregion

locks = AsyncLocks(AsyncSQLiteBackend("cache.db"))  # every process of this machine


async def nightly_export() -> str:
    lock = await locks.try_lock("job:nightly-export", ttl=600)
    if lock is None:
        return "skipped"  # another process runs it
    async with lock:
        orders = await fetch("SELECT id, total FROM orders WHERE status = 'done'")
        await asyncio.sleep(0.5)  # the export itself
    return f"exported {len(orders)}"
