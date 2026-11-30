import os
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemcachedBackend

backend = MemcachedBackend(os.environ["MEMCACHED_HOST"], port=int(os.environ["MEMCACHED_PORT"]))
cache = Cache(backend)


class Rates(TypedDict):
    id: int


@cache(ttl=60)  # fresh for 60 seconds, then the next call refreshes it
def get_rates() -> Rates:
    return Rates(id=1)  # what the partner answers


def main() -> None:
    assert get_rates() == Rates(id=1)
