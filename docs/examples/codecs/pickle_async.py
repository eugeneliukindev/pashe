# region imports and a database
import sqlite3
from dataclasses import dataclass

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.codecs import PickleCodec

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

cache = AsyncCache(
    AsyncMemoryBackend(), codec=PickleCodec(secret="a secret of sixteen bytes or more")
)  # this process alone


@dataclass
class Product:
    name: str
    price: int


@cache(ttl=60, key="product:{product_id}")
async def get_product(product_id: int) -> Product:
    product = await fetch_one("SELECT * FROM products WHERE id = ?", product_id)
    return Product(product["name"], product["price"])  # any object pickle holds, signed with the secret
