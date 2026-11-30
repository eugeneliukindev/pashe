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


# endregion

locks = Locks(SQLiteBackend("cache.db"))  # every process of this machine


def nightly_export() -> str:
    lock = locks.try_lock("job:nightly-export", ttl=600)
    if lock is None:
        return "skipped"  # another process runs it
    with lock:
        orders = fetch("SELECT id, total FROM orders WHERE status = 'done'")
        time.sleep(0.5)  # the export itself
    return f"exported {len(orders)}"
