# region imports and a database
import sqlite3
import time

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend
from pashe.options import Load, Stale, Stampede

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

cache = Cache(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine


@cache(
    ttl=60,
    key="report:{status}",
    stale=Stale(while_revalidate=600),  # the old report answers at once while a new one is built
    stampede=Stampede(lock_for=30),  # one process builds it, the others wait for it
    load=Load(max_at_once=2),  # at most two reports build at once in a process
)
def get_report(status: str) -> int:
    time.sleep(0.5)  # seconds, on a real database
    row = fetch_one("SELECT sum(total) AS total FROM orders WHERE status = ?", status)
    return row["total"]
