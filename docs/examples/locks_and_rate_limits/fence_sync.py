# region imports and a database
import sqlite3

from pashe import Locks
from pashe.backends import SQLiteBackend

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, total INTEGER, status TEXT);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 40, 'done'), (2, 'bob@example.com', 25, 'pending');
    CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, total INTEGER, fence INTEGER);
    INSERT OR REPLACE INTO reports VALUES (1, 0, 0);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


def execute(sql, *args):
    return db.execute(sql, args).rowcount


# endregion

locks = Locks(SQLiteBackend("cache.db"))  # every process of this machine


def build_report() -> bool:
    with locks.lock("report", ttl=30) as lock:
        row = fetch_one("SELECT sum(total) AS total FROM orders")
        fence = lock.fence()  # greater than the fence of every holder before
        # a holder that lost the lock has a lower fence: its write changes nothing
        saved = execute(
            "UPDATE reports SET total = ?, fence = ? WHERE id = 1 AND fence < ?", row["total"], fence, fence
        )
    return saved == 1
