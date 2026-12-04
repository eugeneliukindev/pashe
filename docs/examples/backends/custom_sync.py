# region imports and a database
import math
import re
import sqlite3
import threading
import time

from pashe import Cache
from pashe.backends import Backend
from pashe.errors import EntryTypeError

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

INTEGER = re.compile(rb"0|-?[1-9][0-9]*")  # as Redis counts: no leading 0


class DictBackend(Backend):
    shared_by_processes = False  # this process alone

    def __init__(self):
        self.entries = {}  # your store: a value and when it expires, under each key
        self.lock = threading.Lock()  # several threads call it at once

    def _live(self, key):
        value, expires_at = self.entries.get(key, (None, math.inf))
        return value if time.monotonic() < expires_at else None

    def _store(self, key, value, ttl):
        self.entries[key] = (value, math.inf if ttl is None else time.monotonic() + ttl)

    def get_many(self, keys, /):
        with self.lock:
            return [self._live(key) for key in keys]

    def set_many(self, values, /, *, ttl=None):
        with self.lock:
            for key, value in values.items():
                self._store(key, value, ttl)

    def add(self, key, value, /, *, ttl=None):
        with self.lock:
            if self._live(key) not in {None, value}:
                return False
            self._store(key, value, ttl)
            return True

    def delete(self, key, /):
        with self.lock:
            existed = self._live(key) is not None
            self.entries.pop(key, None)
            return existed

    def delete_all(self, start="", /, *, but=""):
        with self.lock:
            deleted = [key for key in self.entries if key.startswith(start) and not (but and key.startswith(but))]
            for key in deleted:
                del self.entries[key]
            return len(deleted)

    def incr(self, key, by, /, *, ttl=None):
        with self.lock:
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

    def expire(self, key, ttl, /):
        with self.lock:
            value = self._live(key)
            if value is None:
                return False
            self._store(key, value, ttl)
            return True

    def ttl(self, key, /):
        with self.lock:
            if self._live(key) is None:
                return None
            return self.entries[key][1] - time.monotonic()

    def set_if_equals(self, key, value, new_value, /, *, ttl=None):
        if self._live(key) != value:
            return False
        self._store(key, new_value, ttl)
        return True

    def delete_if_equals(self, key, value, /):
        with self.lock:
            if self._live(key) != value:
                return False
            del self.entries[key]
            return True

    def expire_if_equals(self, key, value, ttl, /):
        with self.lock:
            if self._live(key) != value:
                return False
            self._store(key, value, ttl)
            return True

    def ping(self):
        pass  # a dict always answers

    def open(self):
        pass  # a dict needs nothing started

    def close(self):
        pass  # a dict holds nothing to release


cache = Cache(DictBackend())


@cache(ttl=60, key="name:{user_id}")
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]
