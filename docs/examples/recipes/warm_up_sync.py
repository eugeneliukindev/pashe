# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import SQLiteBackend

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


# endregion

cache = Cache(SQLiteBackend("cache.db"))  # every process of this machine

best_sellers = ["Kettle", "Lamp"]


@cache(ttl=3600, key="price:{product}")
def get_price(product: str) -> int:
    row = fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]


def warm_up() -> None:
    for product in best_sellers:
        if get_price.get(product) is None:  # another process may have warmed it
            get_price.refresh(product)
