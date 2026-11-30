# region imports and a database
import sqlite3

from pashe import RateLimiter
from pashe.backends import SQLiteBackend
from pashe.ratelimit import SlidingWindow

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, status TEXT, total INTEGER);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 'done', 40), (2, 'bob@example.com', 'pending', 25);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


# endregion

limiter = RateLimiter(SQLiteBackend("limits.db"))  # every process of this machine


@limiter.limited(SlidingWindow.per_minute(2), key="report:{user}")  # every call of the function
def build_report(user: str) -> int:
    row = fetch_one("SELECT sum(total) AS total FROM orders")
    return row["total"]
