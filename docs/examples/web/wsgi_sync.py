# region imports and a database
import json
import sqlite3
from collections.abc import Iterable
from wsgiref.types import StartResponse, WSGIEnvironment

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.wsgi import CacheHeadersMiddleware
from pashe.web import CacheHeadersHook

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

headers = CacheHeadersHook()  # records the cached calls of each request
cache = Cache(MemoryBackend(), hooks=[headers])  # every cache the application calls gets it


@cache(ttl=60, key="product:{product_id}")
def get_product(product_id: int) -> str:
    product = fetch_one("SELECT id, name FROM products WHERE id = ?", product_id)
    return json.dumps(product)


def app(_environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:  # Django, Flask
    body = get_product(1).encode()
    start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
    return [body]


application = CacheHeadersMiddleware(app, hook=headers)
