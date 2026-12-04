# region imports and a database
import os
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.codecs import BytesCodec
from pashe.contrib.cryptography import AESCipher

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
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


@cache(ttl=60, key="product:{product_id}")  # as the cache: JSON
async def get_product(product_id: int) -> dict:
    return await fetch_one("SELECT name, price FROM products WHERE id = ?", product_id)


@cache(ttl=60, key="page:{product_id}", codec=BytesCodec())  # the text as it is
async def render_page(product_id: int) -> str:
    product = await get_product(product_id)
    return f"<h1>{product['name']}</h1>"


@cache(ttl=300, key="email:{user_id}", cipher=AESCipher(secret=os.environ["CACHE_SECRET"]))  # encrypted
async def get_email(user_id: int) -> str:
    user = await fetch_one("SELECT email FROM users WHERE id = ?", user_id)
    return user["email"]
