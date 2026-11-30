import os
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemcachedBackend
from pashe.options import Stale

backend = MemcachedBackend(os.environ["MEMCACHED_HOST"], port=int(os.environ["MEMCACHED_PORT"]))
cache = Cache(backend)


class Prices(TypedDict):
    id: int


@cache(ttl=60, stale=Stale(while_revalidate=30))
def get_prices() -> Prices:
    return Prices(id=1)  # your slow query


def main() -> None:
    assert get_prices() == Prices(id=1)
