from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


@cache(ttl=300, key="user:{user_id}")
async def get_user(user_id: int) -> dict[str, int]:
    return {"id": user_id}  # your query to the database
