# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import IfError, Stale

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


async def execute(sql, *args):
    await fetch(sql, *args)


# endregion

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache(
    ttl=60,
    key="price:{product}",
    tags=["price:{product}"],
    stale=Stale(while_revalidate=600, if_error=IfError(stale_for=3600, on=sqlite3.OperationalError)),
)
async def get_price(product: str) -> int:
    row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]


async def set_price(product: str, price: int) -> None:
    await execute("UPDATE products SET price = ? WHERE name = ?", price, product)
    await cache.invalidate_tags(f"price:{product}")


@cache.batch(ttl=60, key="list_price:{}", tags=["price:{}"])
async def get_prices(products: list[str]) -> dict[str, int]:
    marks = ", ".join("?" * len(products))
    rows = await fetch(f"SELECT name, price FROM products WHERE name IN ({marks})", *products)
    return {row["name"]: row["price"] for row in rows}
