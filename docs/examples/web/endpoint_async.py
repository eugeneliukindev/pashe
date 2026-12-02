# region imports and a database
import sqlite3

import aiosqlite
from fastapi import FastAPI
from pydantic import BaseModel

from pashe import AsyncCache
from pashe.asgi import CacheHeadersMiddleware
from pashe.web import CacheHeadersHook, Sharing
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.pydantic import PydanticCodec
from pashe.options import Stale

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


class Product(BaseModel):
    id: int
    name: str
    lang: str


headers = CacheHeadersHook()
cache = AsyncCache(AsyncMemoryBackend(), codec=PydanticCodec(), hooks=[headers])
app = FastAPI()
app.add_middleware(CacheHeadersMiddleware, hook=headers, sharing=Sharing.PUBLIC)  # the same for every user


@app.get("/products/{product_id}")
@cache(ttl=60, key="product:{product_id}:{lang}", tags=["product:{product_id}"], stale=Stale(while_revalidate=30))
async def product(product_id: int, lang: str = "en") -> Product:
    product = await fetch_one("SELECT id, name FROM products WHERE id = ?", product_id)
    return Product(**product, lang=lang)


async def rename(product_id: int, name: str) -> None:
    await execute("UPDATE products SET name = ? WHERE id = ?", name, product_id)
    await cache.invalidate_tags(f"product:{product_id}")  # every language of it refreshes
