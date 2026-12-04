# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend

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


@cache.batch(ttl=60, key="name:{}")
def get_names(user_ids: list[int]) -> dict[int, str]:
    marks = ", ".join("?" * len(user_ids))
    users = fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
    return {user["id"]: user["name"] for user in users}


def list_names(user_ids: list[int]) -> list[str]:
    return list(get_names(user_ids).values())
