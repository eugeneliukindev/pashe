# region imports and a database
import sqlite3
import time

from pashe import Locks
from pashe.backends import SQLiteBackend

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


@locks.locked(ttl=30, key="report:{status}")  # every call under the lock of its key
def build_report(status: str) -> int:
    row = fetch_one("SELECT sum(total) AS total FROM orders WHERE status = ?", status)
    time.sleep(0.5)  # a slow report
    return row["total"]
