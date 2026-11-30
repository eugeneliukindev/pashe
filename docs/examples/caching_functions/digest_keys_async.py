# region imports and a database
import sqlite3
from dataclasses import dataclass

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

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


# endregion

cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:")  # every key starts with the prefix


@dataclass
class Filters:
    category: str
    names: set[str]


@cache(ttl=60, key="search:{filters.category}:{filters:blake2b}")
async def search(filters: Filters) -> list[int]:
    products = await fetch("SELECT id, name FROM products WHERE category = ?", filters.category)
    return [product["id"] for product in products if product["name"] in filters.names]
