# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, email TEXT, total INTEGER, status TEXT);
    INSERT OR REPLACE INTO orders VALUES (1, 'ada@example.com', 40, 'done'), (2, 'bob@example.com', 25, 'pending');
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


# endregion

cache = Cache(MemoryBackend(), hmac_key="a secret of sixteen bytes or more")  # this process alone


@cache(ttl=300, key="orders:{email:hmac}", tags=["orders:{email:hmac}"])
def list_orders(email: str) -> list[int]:
    return [order["id"] for order in fetch("SELECT id FROM orders WHERE email = ?", email)]


def key_of(email: str) -> str:
    return cache.format("orders:{email:hmac}", email=email)  # the key of that call, to find it
