# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Store

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, total INTEGER, status TEXT);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 40, 'done'), (2, 'bob@example.com', 25, 'pending');
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


# endregion

cache = Cache(MemoryBackend())  # this process alone


@cache(ttl=3600, key="order:{order_id}", store=Store(when=lambda order: order["status"] == "done"))
def get_order(order_id: int) -> dict:
    order = fetch_one("SELECT status FROM orders WHERE id = ?", order_id)
    return {"status": order["status"]}
