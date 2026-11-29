# --8<-- [start:show]
import os
from typing import TypedDict

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend
from pashe.options import Stampede

cache = Cache(RedisBackend(Redis.from_url(os.environ["REDIS_URL"])))


class Product(TypedDict):
    id: int


@cache(ttl=60)  # share_loads is on by default
def get_product(product_id: int) -> Product:
    return Product(id=product_id)  # your query


@cache(ttl=60, stampede=Stampede(share_loads=False))  # every call loads on its own
def get_quote(product_id: int) -> Product:
    return Product(id=product_id)  # a result each caller changes


# --8<-- [end:show]
def main() -> None:
    get_product(1)
    get_quote(1)
