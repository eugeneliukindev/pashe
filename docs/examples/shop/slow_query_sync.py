from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJsonCodec

cache = Cache(MemoryBackend(), prefix="shop:", codec=MsgspecJsonCodec())
queries: list[int] = []  # what the database was asked


@dataclass
class Product:
    id: int
    name: str
    category: str
    price_cents: int


def query_product(product_id: int) -> Product:  # your database
    queries.append(product_id)
    return Product(product_id, "Coffee beans", "coffee", 1290)


@cache(ttl=300, key="product:{product_id}")
def get_product(product_id: int) -> Product:
    return query_product(product_id)


def main() -> None:
    get_product(1)  # asks the database and stores the product
    get_product(1)  # answered from the cache
    assert queries == [1]
