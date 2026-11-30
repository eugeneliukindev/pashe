from examples.shop.data_sync import db
from examples.shop.shop_sync import cache


@cache.batch(ttl=300, key="price:{}")
def get_prices(product_ids: list[int]) -> dict[int, int]:
    marks = ", ".join("?" * len(product_ids))
    sql = f"SELECT id, price_cents FROM products WHERE id IN ({marks})"
    return dict(db.execute(sql, product_ids).fetchall())


def main() -> None:
    get_prices([1, 2])  # one query for both
    get_prices([1, 2, 3])  # a query only for 3
