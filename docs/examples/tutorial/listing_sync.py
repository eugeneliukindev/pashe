# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import IfError, Stale

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


def execute(sql, *args):
    fetch(sql, *args)


# endregion

cache = Cache(MemoryBackend())  # this process alone


@cache(
    ttl=60,
    key="price:{product}",
    tags=["price:{product}"],
    stale=Stale(while_revalidate=600, if_error=IfError(stale_for=3600, on=sqlite3.OperationalError)),
)
def get_price(product: str) -> int:
    row = fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]


def set_price(product: str, price: int) -> None:
    execute("UPDATE products SET price = ? WHERE name = ?", price, product)
    cache.invalidate_tags(f"price:{product}")


@cache.batch(ttl=60, key="list_price:{}", tags=["price:{}"])
def get_prices(products: list[str]) -> dict[str, int]:
    marks = ", ".join("?" * len(products))
    rows = fetch(f"SELECT name, price FROM products WHERE name IN ({marks})", *products)
    return {row["name"]: row["price"] for row in rows}
