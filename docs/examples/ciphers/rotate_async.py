# region imports and a database
import os
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.cryptography import AESCipher

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
""")


async def fetch(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        db.row_factory = sqlite3.Row
        rows = await db.execute_fetchall(sql, args)
    return [dict(row) for row in rows]


async def fetch_one(sql, *args):
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


# endregion

OLD = "the old secret of sixteen bytes"

backend = AsyncMemoryBackend()  # this process alone
before = AsyncCache(backend, cipher=AESCipher(secret=OLD))
after = AsyncCache(backend, cipher=AESCipher(secret=os.environ["CACHE_SECRET"], old_secrets=[OLD]))


async def get_email(user_id: int) -> str:
    user = await fetch_one("SELECT email FROM users WHERE id = ?", user_id)
    return user["email"]


get_email_before = before(ttl=300, key="email:{user_id}")(get_email)
get_email_after = after(ttl=300, key="email:{user_id}")(get_email)
