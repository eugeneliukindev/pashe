# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.hooks import ErrorEvent, Hook, CallEvent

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

calls: list[str] = []  # your metrics and logs
failures: list[str] = []


class Metrics(Hook):
    def on_call(self, event: CallEvent) -> None:
        calls.append(f"{event.status.value} {event.key}")  # such as a counter by event.name and status

    def on_error(self, event: ErrorEvent) -> None:
        failures.append(f"{event.operation.value} {event.error}")


cache = Cache(MemoryBackend(), hooks=[Metrics()])


@cache(ttl=60, key="price:{product}")
def get_price(product: str) -> int:
    row = fetch_one("SELECT price FROM products WHERE name = ?", product)
    return row["price"]
