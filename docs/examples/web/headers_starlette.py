# region imports and a database
import sqlite3

import aiosqlite
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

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
cache = AsyncCache(AsyncMemoryBackend(), hooks=[headers])  # this process alone


@cache(ttl=60, key="product:{product_id}")
async def get_product(product_id: int) -> dict[str, object]:
    return await fetch_one("SELECT id, name FROM products WHERE id = ?", product_id)


async def product(request: Request) -> JSONResponse:
    return JSONResponse(await get_product(int(request.path_params["product_id"])))


app = Starlette(
    routes=[Route("/products/{product_id:int}", product)],
    middleware=[Middleware(CacheHeadersMiddleware, hook=headers)],
)
