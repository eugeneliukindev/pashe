# region imports and a database
import sqlite3
import time

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Stampede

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

cache = Cache(MemoryBackend())  # this process alone


@cache(ttl=60, key="price:{product}")
def get_price(product: str) -> int:
    time.sleep(0.2)  # a slow query
    row = fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]


@cache(ttl=60, key="own:{product}", stampede=Stampede(share_loads=False))  # every call loads on its own
def get_price_alone(product: str) -> int:
    time.sleep(0.2)  # a slow query
    row = fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]
