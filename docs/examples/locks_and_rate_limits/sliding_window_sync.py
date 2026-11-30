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


# endregion

limiter = RateLimiter(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine

limit = SlidingWindow(calls=3, per=60)  # about 3 calls in any 60 seconds
same = SlidingWindow.per_minute(3)  # also per_second and per_hour


def search(user: str, text: str) -> list[str]:
    limiter.count(limit, f"user:{user}")  # RateLimitedError over the limit
    products = fetch("SELECT name FROM products WHERE name LIKE ?", f"%{text}%")
    return [product["name"] for product in products]
