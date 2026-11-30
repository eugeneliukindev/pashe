from dataclasses import dataclass

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.msgspec import MsgspecJsonCodec

cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:", codec=MsgspecJsonCodec())
queries: list[int] = []  # what the database was asked


@dataclass
class Product:
    id: int
    name: str
    category: str
    price_cents: int


async def query_product(product_id: int) -> Product:  # your database
    queries.append(product_id)
    return Product(product_id, "Coffee beans", "coffee", 1290)


@cache(ttl=300, key="product:{product_id}")
async def get_product(product_id: int) -> Product:
    return await query_product(product_id)


async def main() -> None:
    await get_product(1)  # asks the database and stores the product
    await get_product(1)  # answered from the cache
    assert queries == [1]
