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


@locks.locked(ttl=60, key="export", max_holders=2)  # at most two exports at once, in every process
def export(status: str) -> int:
    row = fetch_one("SELECT count(*) AS found FROM orders WHERE status = ?", status)
    time.sleep(0.5)  # a slow export
    return row["found"]


def export_by_hand() -> int:
    with locks.lock("export", ttl=60, max_holders=2):  # the same for a block
        row = fetch_one("SELECT count(*) AS found FROM orders")
    return row["found"]
