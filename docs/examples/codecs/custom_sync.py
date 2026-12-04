# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import Codec
from pashe.errors import CodecError, InvalidOptionsError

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


class TextCodec(Codec):
    """Stores a str as it is, so any tool reads it."""

    def encode(self, value, /):
        if not isinstance(value, str):
            raise CodecError(f"{value!r} is not a str")
        return value.encode()

    def decode(self, data, type_, /):
        try:
            return data.decode()
        except UnicodeDecodeError as error:
            raise CodecError("not a text") from error

    def validate(self, type_, /):
        if type_ is not str:
            raise InvalidOptionsError(f"TextCodec stores str, not {type_}")


cache = Cache(MemoryBackend(), codec=TextCodec())


@cache(ttl=60, key="name:{user_id}")
def get_name(user_id: int) -> str:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return user["name"]
