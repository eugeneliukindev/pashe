# region imports and a database
import sqlite3

import aiosqlite
from litestar import Litestar, get
from litestar.middleware import DefineMiddleware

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


# endregion

headers = CacheHeadersHook()
cache = AsyncCache(AsyncMemoryBackend(), hooks=[headers])  # this process alone


@cache(ttl=60, key="products")
async def list_products() -> list[dict[str, object]]:
    return await fetch("SELECT id, name FROM products ORDER BY id")


@get("/products")
async def products() -> list[dict[str, object]]:
    return await list_products()


app = Litestar(
    route_handlers=[products],
    middleware=[DefineMiddleware(CacheHeadersMiddleware, hook=headers)],
)
