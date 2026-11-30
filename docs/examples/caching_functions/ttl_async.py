import os
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemcachedBackend

backend = AsyncMemcachedBackend(os.environ["MEMCACHED_HOST"], port=int(os.environ["MEMCACHED_PORT"]))
cache = AsyncCache(backend)


class Rates(TypedDict):
    id: int


@cache(ttl=60)  # fresh for 60 seconds, then the next call refreshes it
async def get_rates() -> Rates:
    return Rates(id=1)  # what the partner answers


async def main() -> None:
    assert await get_rates() == Rates(id=1)
