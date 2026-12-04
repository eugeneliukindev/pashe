# region imports and a database
import sqlite3

from flask import Flask

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.wsgi import CacheHeadersMiddleware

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

cache = Cache(MemoryBackend())
app = Flask(__name__)
app.wsgi_app = CacheHeadersMiddleware(app.wsgi_app)


@cache(ttl=60, key="product:{product_id}")
def get_product(product_id: int) -> dict[str, object]:
    product = fetch_one("SELECT id, name FROM products WHERE id = ?", product_id)
    return product


@app.get("/products/<int:product_id>")
def product(product_id: int) -> dict[str, object]:
    return get_product(product_id)
