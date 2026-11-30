import os
from datetime import timedelta
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemcachedBackend
from pashe.options import Stale

backend = AsyncMemcachedBackend(os.environ["MEMCACHED_HOST"], port=int(os.environ["MEMCACHED_PORT"]))
cache = AsyncCache(backend)


class Rates(TypedDict):
    id: int


@cache(ttl=60, stale=Stale(if_error=timedelta(minutes=10), if_error_on=(ConnectionError, TimeoutError)))
async def get_rates() -> Rates:
    return Rates(id=1)  # what the partner answers


async def main() -> None:
    assert await get_rates() == Rates(id=1)
