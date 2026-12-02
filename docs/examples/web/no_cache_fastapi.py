# region imports and a database
import sqlite3
from collections.abc import MutableMapping
from typing import Any

import aiosqlite
from fastapi import FastAPI

from pashe import AsyncCache
from pashe.asgi import CacheHeadersMiddleware
from pashe.web import CacheHeadersHook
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


async def fetch_one(sql, *args):
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


# endregion

headers = CacheHeadersHook()
cache = AsyncCache(AsyncMemoryBackend(), hooks=[headers])
app = FastAPI()


def is_staff(scope: MutableMapping[str, Any]) -> bool:
    return (b"x-role", b"staff") in scope["headers"]  # as your authentication says


app.add_middleware(CacheHeadersMiddleware, hook=headers, bypass_when=is_staff)


@cache(ttl=60, key="product:{product_id}")
async def get_product(product_id: int) -> dict[str, object]:
    product = await fetch_one("SELECT id, name FROM products WHERE id = ?", product_id)
    return product


@app.get("/products/{product_id}")
async def product(product_id: int) -> dict[str, object]:
    return await get_product(product_id)
