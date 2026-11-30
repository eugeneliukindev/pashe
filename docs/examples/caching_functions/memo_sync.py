# region imports and a database
import sqlite3

from redis import Redis

import pashe
from pashe import Cache
from pashe.contrib.redis import RedisBackend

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

cache = Cache(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine


@cache(ttl=300, key="user:{user_id}")
def get_user(user_id: int) -> dict:
    return fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)


def can_edit(user_id: int) -> bool:
    return (get_user(user_id))["name"] == "Ada"  # reads the user again


def show_profile(user_id: int) -> str:
    with pashe.memo():  # around one request
        user = get_user(user_id)  # reads the backend
        editable = can_edit(user_id)  # the same key: from memory
    return f"{user['name']}, editable: {editable}"
