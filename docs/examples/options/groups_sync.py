# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Load, NotFound, Stale, Stampede, Store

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


class UserNotFoundError(LookupError):
    pass


@cache(
    ttl=60,
    key="name:{user_id}",
    stale=Stale(while_revalidate=30),  # when an old result still answers
    stampede=Stampede(jitter=0.1),  # how the callers of a key share its loads
    load=Load(max_at_once=10),  # how much a load may cost the source
    store=Store(when=lambda name: name != ""),  # which results are stored
    not_found=NotFound(ttl=30, on=UserNotFoundError),  # which errors are stored as answers
)
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    if user is None:
        raise UserNotFoundError(user_id)
    return user["name"]
