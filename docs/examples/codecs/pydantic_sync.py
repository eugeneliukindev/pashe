# region imports and a database
import sqlite3

from pydantic import BaseModel

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.pydantic import PydanticCodec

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

cache = Cache(MemoryBackend(), codec=PydanticCodec())  # this process alone


class Product(BaseModel):
    name: str
    price: int


@cache(ttl=60, key="product:{product_id}")
def get_product(product_id: int) -> Product:
    product = fetch_one("SELECT * FROM products WHERE id = ?", product_id)
    return Product(name=product["name"], price=product["price"])  # comes back as a Product, validated
