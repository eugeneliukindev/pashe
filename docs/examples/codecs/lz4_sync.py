# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.lz4 import LZ4Compressor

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

cache = Cache(MemoryBackend(), compressor=LZ4Compressor(min_bytes=1024))  # this process alone


@cache(ttl=60, key="catalogue")
def list_products() -> list:
    return fetch("SELECT name, category, price FROM products") * 100
