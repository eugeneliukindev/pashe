# region imports and a database
import sqlite3
from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


# endregion

cache = Cache(MemoryBackend(), prefix="shop:")  # every key starts with the prefix


@dataclass
class Filters:
    category: str
    names: set[str]


@cache(ttl=60, key="search:{filters.category}:{filters:blake2b}")
def search(filters: Filters) -> list[int]:
    products = fetch("SELECT id, name FROM products WHERE category = ?", filters.category)
    return [product["id"] for product in products if product["name"] in filters.names]
