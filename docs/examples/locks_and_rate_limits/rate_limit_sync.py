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

limiter = RateLimiter(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine


@limiter.limited(SlidingWindow.per_minute(2), key="report:{user}")  # every call of the function
def build_report(user: str) -> int:
    row = fetch_one("SELECT sum(total) AS total FROM orders")
    return row["total"]


def search(ip: str, text: str) -> list[str]:
    limiter.count(SlidingWindow.per_minute(100), f"ip:{ip}")  # by hand; RateLimitedError over the limit
    products = fetch("SELECT name FROM products WHERE name LIKE ?", f"%{text}%")
    return [product["name"] for product in products]
