# region imports and a database
import sqlite3
import time

from pashe import Locks
from pashe.backends import SQLiteBackend
from pashe.errors import LockTimeoutError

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

locks = Locks(SQLiteBackend("cache.db"))  # every process of this machine


def build_report() -> str:
    try:
        with locks.lock("report", ttl=30, timeout=0.2):  # wait at most 0.2 seconds
            row = fetch_one("SELECT sum(total) AS total FROM orders")
            time.sleep(1)  # a slow report
    except LockTimeoutError:
        return "someone else builds it"
    return f"sold for {row['total']}"
