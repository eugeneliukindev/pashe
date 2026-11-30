from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend(), prefix="shop:")
queries: list[list[int]] = []  # what the database was asked


def query_prices(product_ids: list[int]) -> dict[int, int]:  # your database: one query for all of them
    queries.append(product_ids)
    return {product_id: 100 * product_id for product_id in product_ids}


@cache.batch(ttl=300, key="price:{}")
def get_prices(product_ids: list[int]) -> dict[int, int]:
    return query_prices(product_ids)


def main() -> None:
    get_prices([1, 2])  # one query for both
    get_prices([1, 2, 3])  # a query only for 3
    assert queries == [[1, 2], [3]]
