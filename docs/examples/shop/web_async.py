# region imports and a database
import math
import sqlite3
from dataclasses import dataclass

import aiosqlite
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from pashe import AsyncCache, AsyncRateLimiter
from pashe.asgi import CacheHeadersMiddleware
from pashe.web import CacheHeadersHook
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.msgspec import MsgspecJSONCodec
from pashe.errors import RateLimitedError
from pashe.limits import SlidingWindow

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
backend = AsyncMemoryBackend()  # Redis, once the service has several processes
cache = AsyncCache(backend, prefix="shop:", codec=MsgspecJSONCodec(), hooks=[headers])
limiter = AsyncRateLimiter(backend, prefix="shop:")

app = FastAPI()
app.add_middleware(CacheHeadersMiddleware, hook=headers)  # ETag, Cache-Control and Cache-Status


@dataclass
class Product:
    id: int
    name: str
    category: str
    price: int


@cache(ttl=300, key="product:{product_id}")
async def get_product(product_id: int) -> Product:
    product = await fetch_one("SELECT * FROM products WHERE id = ?", product_id)
    return Product(product["id"], product["name"], product["category"], product["price"])


@app.exception_handler(RateLimitedError)
async def rate_limited(request: Request, error: RateLimitedError) -> JSONResponse:
    retry_after = str(math.ceil(error.retry_after_seconds))
    return JSONResponse({"detail": str(error)}, status_code=429, headers={"Retry-After": retry_after})


@app.get("/products/{product_id}")
async def product_page(product_id: int, request: Request) -> Product:
    client = request.client.host if request.client else "unknown"
    await limiter.count(SlidingWindow.per_minute(600), f"client:{client}")
    return await get_product(product_id)
