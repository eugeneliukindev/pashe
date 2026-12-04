# region imports and a database
import sqlite3

import pashe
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


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


def execute(sql, *args):
    fetch(sql, *args)


# endregion

cache = Cache(MemoryBackend())  # this process alone


@cache(ttl=60, key="name:{user_id}")
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]


def rename(user_id: int, name: str) -> None:
    execute("UPDATE users SET name = ? WHERE id = ?", name, user_id)


def read_fresh(user_id: int) -> str:
    with pashe.no_cache():  # every cached call of the block loads
        return get_name(user_id)
