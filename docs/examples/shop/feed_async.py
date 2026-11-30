from examples.shop.data_async import db, start
from examples.shop.shop_async import cache


@cache.batch(ttl=300, key="price:{}")
async def get_prices(product_ids: list[int]) -> dict[int, int]:
    marks = ", ".join("?" * len(product_ids))
    sql = f"SELECT id, price_cents FROM products WHERE id IN ({marks})"
    rows = await db.execute_fetchall(sql, product_ids)
    return {row[0]: row[1] for row in rows}  # id: price_cents


async def main() -> None:
    await start()  # opens the database of the shop
    await get_prices([1, 2])  # one query for both
    await get_prices([1, 2, 3])  # a query only for 3
