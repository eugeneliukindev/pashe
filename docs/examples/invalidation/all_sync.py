# region imports and a database
import sqlite3

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend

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

cache = Cache(RedisBackend(Redis.from_url("redis://localhost:6379")), prefix="shop:")  # every process of every machine


@cache(ttl=3600, key="report:{status}")
def get_report(status: str) -> int:
    row = fetch_one("SELECT sum(total) AS total FROM orders WHERE status = ?", status)
    return row["total"]


def after_a_fix_of_the_report() -> None:
    get_report.invalidate_all()  # every report is a miss now, whatever its status


def free_the_space() -> int:
    return cache.delete_all(starting_with="report:")  # the keys go now; locks and limits stay
