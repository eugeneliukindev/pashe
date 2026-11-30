# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemcachedBackend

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

cache = Cache(MemcachedBackend("localhost"))  # every process of every machine


@cache.batch(ttl=300, key="name:{}")  # each item under a key of its own
def get_names(user_ids: list[int]) -> dict[int, str]:
    marks = ", ".join("?" * len(user_ids))
    users = fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
    return {user["id"]: user["name"] for user in users}
