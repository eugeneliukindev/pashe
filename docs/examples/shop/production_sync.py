# region imports and a database
import sqlite3

from redis import Redis

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.contrib.redis import RedisBackend, RedisPubSubBus
from pashe.options import Fallback
from pashe.buses import Invalidation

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


def execute(sql, *args):
    fetch(sql, *args)


# endregion

client = Redis.from_url("redis://localhost:6379")
cache = Cache(
    NearCacheBackend(
        MemoryBackend(max_entries=10_000),  # hot entries in the memory of the worker
        RedisBackend(client),  # every worker of every server
        local_ttl=5,
        # a write through pashe drops the copies of the other workers
        invalidation=Invalidation(RedisPubSubBus(client)),
    ),
    fallback=Fallback(MemoryBackend(max_entries=1_000), ttl=30),  # answers while Redis is down
)


@cache(ttl=300, key="price:{product}", tags=["price:{product}"])
def get_price(product: str) -> int:
    row = fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]


def set_price(product: str, price: int) -> None:
    execute("UPDATE products SET price = ? WHERE name = ?", price, product)
    get_price.delete(product)
