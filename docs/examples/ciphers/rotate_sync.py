# region imports and a database
import os
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.cryptography import AESCipher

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

OLD = "the old secret of sixteen bytes"

backend = MemoryBackend()  # this process alone
before = Cache(backend, cipher=AESCipher(secret=OLD))
after = Cache(backend, cipher=AESCipher(secret=os.environ["CACHE_SECRET"], old_secrets=[OLD]))


def get_email(user_id: int) -> str:
    user = fetch_one("SELECT email FROM users WHERE id = ?", user_id)
    return user["email"]


get_email_before = before(ttl=300, key="email:{user_id}")(get_email)
get_email_after = after(ttl=300, key="email:{user_id}")(get_email)
