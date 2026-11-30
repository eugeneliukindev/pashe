# region imports and a database
import sqlite3

from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from pashe import RateLimiter
from pashe.contrib.redis import RedisBackend
from pashe.ratelimit import FixedWindow, SlidingWindow

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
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

client = Redis(
    host="127.0.0.1", port=1, socket_timeout=0.2, retry=Retry(NoBackoff(), retries=0)
)  # nothing listens there: a Redis that is down
limiter = RateLimiter(RedisBackend(client))

logins = FixedWindow(calls=5, per=900, ban_for=3600)  # 5 attempts in 15 minutes: an hour of ban


def search(text: str) -> int:
    limiter.count(SlidingWindow.per_minute(100), "search")  # Redis is down: the call gets through
    row = fetch_one("SELECT count(*) AS found FROM products WHERE name LIKE ?", f"%{text}%")
    return row["found"]


def log_in(email: str) -> bool:
    limiter.count(logins, f"login:{email}", fail_open=False)  # Redis is down: BackendError
    return bool(fetch("SELECT id FROM users WHERE email = ?", email))
