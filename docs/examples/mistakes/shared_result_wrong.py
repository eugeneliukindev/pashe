import asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


@cache(ttl=60, key="cart:{user_id}")
async def get_cart(user_id: int) -> list[str]:
    await asyncio.sleep(0.01)  # a query
    return ["kettle"]
