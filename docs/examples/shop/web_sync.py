import math
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from pashe import Cache, RateLimiter
from pashe.asgi import CacheHeadersHook, CacheHeadersMiddleware
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJsonCodec
from pashe.errors import RateLimitedError
from pashe.ratelimit import SlidingWindow

headers = CacheHeadersHook()
backend = MemoryBackend()  # Redis, once the service has several processes
cache = Cache(backend, prefix="shop:", codec=MsgspecJsonCodec(), hooks=[headers])
limiter = RateLimiter(backend, prefix="shop:")

app = FastAPI()
app.add_middleware(CacheHeadersMiddleware, hook=headers)  # ETag, Cache-Control and Cache-Status


@dataclass
class Product:
    id: int
    name: str
    category: str
    price_cents: int


@cache(ttl=300, key="product:{product_id}")
def get_product(product_id: int) -> Product:
    return Product(product_id, "Coffee beans", "coffee", 990)  # your database


@app.exception_handler(RateLimitedError)
async def rate_limited(request: Request, error: RateLimitedError) -> JSONResponse:
    retry_after = str(math.ceil(error.retry_after_seconds))
    return JSONResponse({"detail": str(error)}, status_code=429, headers={"Retry-After": retry_after})


@app.get("/products/{product_id}")
def product_page(product_id: int, request: Request) -> Product:
    client = request.client.host if request.client else "unknown"
    limiter.count(SlidingWindow.per_minute(600), f"client:{client}")
    return get_product(product_id)
