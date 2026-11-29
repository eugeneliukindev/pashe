# --8<-- [start:show]
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Invalidation, Stale

cache = AsyncCache(AsyncMemoryBackend())


class Product(TypedDict):
    id: int
    price_cents: int


@cache(ttl=300, tags=["catalog"], stale=Stale(while_revalidate=60))
async def get_product(product_id: int) -> Product:
    return Product(id=product_id, price_cents=1999)  # your database


async def after_the_prices_changed() -> None:
    await cache.invalidate_tags("catalog", invalidation=Invalidation.SOFT)  # stale, not misses


# --8<-- [end:show]
async def main() -> None:
    await get_product(1)
    await after_the_prices_changed()
    await get_product(1)
