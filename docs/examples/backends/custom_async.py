# region imports and a database
import math
import re
import sqlite3
import time

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncBackend
from pashe.errors import EntryTypeError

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

INTEGER = re.compile(rb"0|-?[1-9][0-9]*")  # as Redis counts: no leading 0


class DictBackend(AsyncBackend):
    shared_by_processes = False  # this process alone

    def __init__(self):
        self.entries = {}  # your store: a value and when it expires, under each key

    def _live(self, key):
        value, expires_at = self.entries.get(key, (None, math.inf))
        return value if time.monotonic() < expires_at else None

    def _store(self, key, value, ttl):
        self.entries[key] = (value, math.inf if ttl is None else time.monotonic() + ttl)

    async def get_many(self, keys, /):
        return [self._live(key) for key in keys]

    async def set_many(self, values, /, *, ttl=None):
        for key, value in values.items():
            self._store(key, value, ttl)

    async def add(self, key, value, /, *, ttl=None):
        if self._live(key) not in {None, value}:
            return False
        self._store(key, value, ttl)
        return True

    async def delete(self, key, /):
        existed = self._live(key) is not None
        self.entries.pop(key, None)
        return existed

    async def delete_all(self, start="", /, *, but=""):
        deleted = [key for key in self.entries if key.startswith(start) and not (but and key.startswith(but))]
        for key in deleted:
            del self.entries[key]
        return len(deleted)

    async def incr(self, key, by, /, *, ttl=None):
        value = self._live(key)
        if value is not None and not INTEGER.fullmatch(value):
            raise EntryTypeError(f"{key} holds no integer")
        count = int(value or 0) + by
        if not -(2**63) <= count < 2**63:
            raise OverflowError(f"{key} is past 64 bits")
        if value is None:
            self._store(key, str(count).encode(), ttl)
        else:  # it keeps its TTL
            self.entries[key] = (str(count).encode(), self.entries[key][1])
        return count

    async def expire(self, key, ttl, /):
        value = self._live(key)
        if value is None:
            return False
        self._store(key, value, ttl)
        return True

    async def ttl(self, key, /):
        if self._live(key) is None:
            return None
        return self.entries[key][1] - time.monotonic()

    async def set_if_equals(self, key, value, new_value, /, *, ttl=None):
        if self._live(key) != value:
            return False
        self._store(key, new_value, ttl)
        return True

    async def delete_if_equals(self, key, value, /):
        if self._live(key) != value:
            return False
        del self.entries[key]
        return True

    async def expire_if_equals(self, key, value, ttl, /):
        if self._live(key) != value:
            return False
        self._store(key, value, ttl)
        return True

    async def ping(self):
        pass  # a dict always answers

    async def open(self):
        pass  # a dict needs nothing started

    async def close(self):
        pass  # a dict holds nothing to release


cache = AsyncCache(DictBackend())


@cache(ttl=60, key="name:{user_id}")
async def get_name(user_id: int) -> str:
    user = await fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]
