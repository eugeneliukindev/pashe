# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Negative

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


class UserNotFoundError(LookupError):
    pass


@cache(ttl=300, key="user:{user_id}", negative=Negative(on=(UserNotFoundError,), ttl=30))
def get_name(user_id: int) -> str:
    users = fetch("SELECT name FROM users WHERE id = ?", user_id)
    if not users:
        raise UserNotFoundError(user_id)  # kept as the answer for 30 s
    return users[0]["name"]
