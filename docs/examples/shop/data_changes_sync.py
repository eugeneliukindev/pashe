from dataclasses import dataclass, replace

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJsonCodec

cache = Cache(MemoryBackend(), prefix="shop:", codec=MsgspecJsonCodec())


@dataclass
class Product:
    id: int
    name: str
    category: str
    price_cents: int


products = {1: Product(1, "Coffee beans", "coffee", 1290)}  # your database


def save_price(product_id: int, price_cents: int) -> None:  # a transaction of your database
    products[product_id] = replace(products[product_id], price_cents=price_cents)


@cache(ttl=300, key="product:{product_id}")
def get_product(product_id: int) -> Product:
    return products[product_id]


@cache(ttl=600, key="category:{category}", tags=["category:{category}"])
def list_category(category: str) -> list[Product]:
    return [product for product in products.values() if product.category == category]


def change_price(product: Product, price_cents: int) -> None:
    save_price(product.id, price_cents)  # commits first: a read before it would store the old price
    get_product.set(replace(product, price_cents=price_cents), product.id)
    cache.invalidate_tags(f"category:{product.category}")


def main() -> None:
    list_category("coffee")
    change_price(get_product(1), 990)
    assert get_product(1).price_cents == 990
    assert list_category("coffee")[0].price_cents == 990
