# region imports and a database
import sqlite3
import time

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


@cache(ttl=300, key="sales:{status}", store=Store(slower_than=0.1))  # kept only if its load took 100 ms or more
def count_orders(status: str) -> int:
    if status == "done":
        time.sleep(0.2)  # a report over many orders
    row = fetch_one("SELECT count(*) AS found FROM orders WHERE status = ?", status)
    return row["found"]
