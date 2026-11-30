# region imports and a database
import sqlite3

from redis import Redis

from pashe import RateLimiter
from pashe.contrib.redis import RedisBackend
from pashe.ratelimit import FixedWindow

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


# endregion

limiter = RateLimiter(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine

logins = FixedWindow(calls=3, per=60, ban_for=300)  # the 4th call bans for 5 min
same = FixedWindow.per_minute(3, ban_for=300)  # also per_second and per_hour


def log_in(email: str) -> bool:
    limiter.count(logins, f"login:{email}")  # RateLimitedError over the limit, or banned
    return bool(fetch("SELECT id FROM users WHERE email = ?", email))
