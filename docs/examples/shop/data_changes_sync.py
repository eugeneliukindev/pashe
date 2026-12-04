# region imports and a database
import sqlite3

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend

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

cache = Cache(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine


@cache(ttl=300, key="price:{name}")
def get_price(name: str) -> int:
    product = fetch_one("SELECT price FROM products WHERE name = ?", name)
    return product["price"]


@cache(ttl=600, key="category:{category}", tags=["category:{category}"])
def list_category(category: str) -> dict[str, int]:
    products = fetch("SELECT name, price FROM products WHERE category = ?", category)
    return {product["name"]: product["price"] for product in products}


def change_price(name: str, price: int) -> None:
    product = fetch_one("UPDATE products SET price = ? WHERE name = ? RETURNING category", price, name)
    get_price.set(price, name)  # the new price is known: no query for it
    cache.invalidate_tags(f"category:{product['category']}")
