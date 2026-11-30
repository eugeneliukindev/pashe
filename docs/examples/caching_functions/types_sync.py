# region imports and a database
import sqlite3
from typing import TypedDict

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


# endregion

cache = Cache(MemoryBackend())  # this process alone


class User(TypedDict):
    id: int
    name: str


@cache(ttl=600, key="user:{user_id}")
def get_user(user_id: int) -> User:  # the annotation is what a stored result decodes as
    user = fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    return User(id=user["id"], name=user["name"])
