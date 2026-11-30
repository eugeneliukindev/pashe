# region imports and a database
import asyncio
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Store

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

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache(ttl=300, key="sales:{status}", store=Store(slower_than=0.1))  # kept only if its load took 100 ms or more
async def count_orders(status: str) -> int:
    if status == "done":
        await asyncio.sleep(0.2)  # a report over many orders
    row = await fetch_one("SELECT count(*) AS found FROM orders WHERE status = ?", status)
    return row["found"]
