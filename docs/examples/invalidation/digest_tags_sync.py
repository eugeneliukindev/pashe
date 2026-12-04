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
    RedisBackend(Redis.from_url("redis://localhost:6379")), hmac_key="a secret of sixteen bytes or more"
)  # every process of every machine


@cache(ttl=300, key="orders:{email:hmac}", tags=["orders:{email:hmac}"])  # stored filled in and hashed
def list_orders(email: str) -> list[int]:
    return [order["id"] for order in fetch("SELECT id FROM orders WHERE email = ?", email)]


def cancel_orders(email: str) -> None:
    execute("DELETE FROM orders WHERE email = ?", email)
    cache.invalidate_tags(cache.format("orders:{email:hmac}", email=email))  # the tag as it is stored
