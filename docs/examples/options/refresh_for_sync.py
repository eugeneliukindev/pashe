# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Stale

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


@cache(ttl=60, key="name:{user_id}", stale=Stale(while_revalidate=600, refresh_timeout=300))  # a slow query
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]
