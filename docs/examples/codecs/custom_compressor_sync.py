# region imports and a database
import sqlite3

import lzma

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.compressors import Compressor
from pashe.errors import CompressorError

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


class LzmaCompressor(Compressor):
    min_bytes = 1024  # a shorter value stays as it is

    def compress(self, data, /):
        return lzma.compress(data)

    def decompress(self, data, /):
        try:
            return lzma.decompress(data)
        except lzma.LZMAError as error:
            raise CompressorError("not lzma data") from error


cache = Cache(MemoryBackend(), compressor=LzmaCompressor())


@cache(ttl=60, key="names:{times}")
def list_names(times: int) -> list[str]:
    users = fetch("SELECT name FROM users ORDER BY id")
    return [user["name"] for user in users] * times
