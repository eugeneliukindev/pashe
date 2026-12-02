# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import NotFoundError
from pashe.hooks import ErrorEvent, Hook
from pashe.options import NotFound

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


class Errors(Hook):
    def on_error(self, event: ErrorEvent) -> None:
        print(event.operation.value, event.error)  # your logs and metrics


cache = Cache(MemoryBackend(), hooks=[Errors()])  # hears of every error that is worked around


@cache(ttl=60, key="name:{user_id}", not_found=NotFound(ttl=30, on=LookupError))
def get_name(user_id: int) -> str:
    users = fetch("SELECT name FROM users WHERE id = ?", user_id)
    if not users:
        raise LookupError(user_id)
    return users[0]["name"]


def show_name(user_id: int) -> str:
    try:
        return get_name(user_id)
    except NotFoundError:  # an answer: there's no such user
        return "nobody"
