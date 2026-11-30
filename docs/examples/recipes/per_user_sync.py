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


def execute(sql, *args):
    fetch(sql, *args)


# endregion

cache = Cache(
    RedisBackend(Redis.from_url("redis://localhost:6379")), key_secret="a secret of sixteen bytes or more"
)  # every process of every machine


@cache(ttl=300, key="orders:{email:hmac}", tags=["orders:{email:hmac}"])  # no email in Redis
def list_orders(email: str) -> list[int]:
    return [order["total"] for order in fetch("SELECT total FROM orders WHERE email = ?", email)]


def place_order(email: str, total: int) -> None:
    execute("INSERT INTO orders (email, total, status) VALUES (?, ?, 'new')", email, total)
    cache.invalidate_tags(cache.fill("orders:{email:hmac}", email=email))
