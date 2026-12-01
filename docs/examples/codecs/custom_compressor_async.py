# region imports and a database
import sqlite3

import aiosqlite

import lzma

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.compressors import Compressor
from pashe.errors import CompressorError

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


cache = AsyncCache(AsyncMemoryBackend(), compressor=LzmaCompressor())


@cache(ttl=60, key="names:{times}")
async def list_names(times: int) -> list[str]:
    users = await fetch("SELECT name FROM users ORDER BY id")
    return [user["name"] for user in users] * times
