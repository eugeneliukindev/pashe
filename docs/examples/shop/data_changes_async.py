# region imports and a database
import sqlite3

import aiosqlite
import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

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
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine


@cache(ttl=300, key="price:{name}")
async def get_price(name: str) -> int:
    product = await fetch_one("SELECT price FROM products WHERE name = ?", name)
    return product["price"]


@cache(ttl=600, key="category:{category}", tags=["category:{category}"])
async def list_category(category: str) -> dict[str, int]:
    products = await fetch("SELECT name, price FROM products WHERE category = ?", category)
    return {product["name"]: product["price"] for product in products}


async def change_price(name: str, price: int) -> None:
    product = await fetch_one("UPDATE products SET price = ? WHERE name = ? RETURNING category", price, name)
    await get_price.set(price, name)  # the new price is known: no query for it
    await cache.invalidate_tags(f"category:{product['category']}")
