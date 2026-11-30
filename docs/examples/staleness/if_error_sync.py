import os
from datetime import timedelta
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemcachedBackend
from pashe.options import Stale

backend = MemcachedBackend(os.environ["MEMCACHED_HOST"], port=int(os.environ["MEMCACHED_PORT"]))
cache = Cache(backend)


class Rates(TypedDict):
    id: int


@cache(ttl=60, stale=Stale(if_error=timedelta(minutes=10), if_error_on=(ConnectionError, TimeoutError)))
def get_rates() -> Rates:
    return Rates(id=1)  # what the partner answers


def main() -> None:
    assert get_rates() == Rates(id=1)
