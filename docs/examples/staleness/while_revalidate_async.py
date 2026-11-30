import os
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemcachedBackend
from pashe.options import Stale

backend = AsyncMemcachedBackend(os.environ["MEMCACHED_HOST"], port=int(os.environ["MEMCACHED_PORT"]))
cache = AsyncCache(backend)


class Prices(TypedDict):
    id: int


@cache(ttl=60, stale=Stale(while_revalidate=30))
async def get_prices() -> Prices:
    return Prices(id=1)  # your slow query


async def main() -> None:
    assert await get_prices() == Prices(id=1)
