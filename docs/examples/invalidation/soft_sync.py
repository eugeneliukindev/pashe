# --8<-- [start:show]
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Invalidation, Stale

cache = Cache(MemoryBackend())


class Product(TypedDict):
    id: int
    price_cents: int


@cache(ttl=300, tags=["catalog"], stale=Stale(while_revalidate=60))
def get_product(product_id: int) -> Product:
    return Product(id=product_id, price_cents=1999)  # your database


def after_the_prices_changed() -> None:
    cache.invalidate_tags("catalog", invalidation=Invalidation.SOFT)  # stale, not misses


# --8<-- [end:show]
def main() -> None:
    get_product(1)
    after_the_prices_changed()
    get_product(1)
