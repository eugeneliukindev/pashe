from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request

from pashe import AsyncCache, AsyncRateLimiter
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.fastapi import rate_limit
from pashe.limits import SlidingWindow

# app/caching.py: one cache and one rate limiter for the whole application, made as the module is imported
backend = AsyncMemoryBackend()
cache = AsyncCache(backend)
limiter = AsyncRateLimiter(backend)


# app/users.py: the functions that read the database carry the cache, the endpoints call them
@cache(ttl=60, key="user:{user_id}", tags=["user:{user_id}"])
async def get_user(user_id: int) -> dict[str, int]:
    return {"id": user_id}


# app/main.py
@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    async with cache, limiter:  # connects as each worker starts, closes after its last request
        yield


app = FastAPI(lifespan=lifespan)


def client_key(request: Request) -> str:
    # behind a proxy, as uvicorn --forwarded-allow-ips sets it; never the first X-Forwarded-For, which the client writes
    return f"ip:{request.scope['client'][0]}"


@app.get("/users/{user_id}", dependencies=[Depends(rate_limit(limiter, SlidingWindow.per_minute(100), key=client_key))])
async def user(user_id: int) -> dict[str, int]:
    return await get_user(user_id)
