from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())  # for async def functions


@cache(ttl=60, key="user:{user_id}")
async def get_user(user_id: int) -> str:
    return "Ada"
