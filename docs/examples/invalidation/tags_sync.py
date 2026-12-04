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


@cache(ttl=600, key="user:{user_id}", tags=["users", "user:{user_id}"])
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]


@cache(ttl=600, key="team:{team_id}", tags=["users", "team:{team_id}"])
def list_team(team_id: int) -> list[str]:
    return [user["name"] for user in fetch("SELECT name FROM users WHERE team = ?", team_id)]


def rename(user_id: int, name: str) -> None:
    user = fetch_one("UPDATE users SET name = ? WHERE id = ? RETURNING team", name, user_id)
    cache.invalidate_tags(f"user:{user_id}", f"team:{user['team']}")
