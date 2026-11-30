# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Store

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

cache = Cache(MemoryBackend())  # this process alone


@cache(ttl=60, key="names:{limit}", store=Store(max_bytes=10))  # 10 bytes of JSON
def list_names(limit: int) -> list[str]:
    return [user["name"] for user in fetch("SELECT name FROM users ORDER BY id LIMIT ?", limit)]
