# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.hooks import Failure, Hook, Outcome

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

calls: list[str] = []  # your metrics and logs
failures: list[str] = []


class Metrics(Hook):
    def on_call(self, outcome: Outcome) -> None:
        calls.append(f"{outcome.status.value} {outcome.key}")  # such as a counter by outcome.name and status

    def on_error(self, failure: Failure) -> None:
        failures.append(f"{failure.operation.value} {failure.error}")


cache = AsyncCache(AsyncMemoryBackend(), hooks=[Metrics()])


@cache(ttl=60, key="price:{product}")
async def get_price(product: str) -> int:
    row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]
