from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())

try:

    @cache(ttl=60, key="user:{user_id}")  # works: async def, or Cache
    def get_user(user_id: int) -> str:
        return "Ada"
except TypeError as error:
    assert "is not async" in str(error)
