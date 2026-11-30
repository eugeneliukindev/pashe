from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Stale

cache = AsyncCache(AsyncMemoryBackend())


class Feed(TypedDict):
    id: int


@cache(ttl=60, stale=Stale(if_slow=300, slow_after=0.2))
async def get_feed() -> Feed:
    return Feed(id=1)  # your slow query
