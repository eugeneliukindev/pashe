# region imports and a database
import sqlite3

from redis import Redis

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


@cache(ttl=600, key="user:{user_id}", tags=["user:{user_id}"])
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]


@cache.batch(ttl=600, key="name:{}", tags=["user:{}"])  # the tag of each item, as of get_name
def get_names(user_ids: list[int]) -> dict[int, str]:
    marks = ", ".join("?" * len(user_ids))
    users = fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
    return {user["id"]: user["name"] for user in users}
