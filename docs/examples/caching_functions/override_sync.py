# region imports and a database
import os
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import BytesCodec
from pashe.contrib.cryptography import AESCipher

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


# endregion

cache = Cache(MemoryBackend())  # this process alone


@cache(ttl=60, key="product:{product_id}")  # as the cache: JSON
def get_product(product_id: int) -> dict:
    return fetch_one("SELECT name, price FROM products WHERE id = ?", product_id)


@cache(ttl=60, key="page:{product_id}", codec=BytesCodec())  # the text as it is
def render_page(product_id: int) -> str:
    product = get_product(product_id)
    return f"<h1>{product['name']}</h1>"


@cache(ttl=300, key="email:{user_id}", cipher=AESCipher(secret=os.environ["CACHE_SECRET"]))  # encrypted
def get_email(user_id: int) -> str:
    user = fetch_one("SELECT email FROM users WHERE id = ?", user_id)
    return user["email"]
