# region imports and a database
import sqlite3

from redis import Redis

from pashe import RateLimiter
from pashe.contrib.redis import RedisBackend
from pashe.ratelimit import SlidingWindow

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


# endregion

limiter = RateLimiter(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine

searches = SlidingWindow.per_minute(8)


def search(user: str, text: str, *, everywhere: bool) -> int:
    limiter.count(searches, f"user:{user}", cost=5 if everywhere else 1)  # everywhere: five calls
    row = fetch_one("SELECT count(*) AS found FROM products WHERE name LIKE ?", f"%{text}%")
    return row["found"]
