# region imports and a database
import os
import sqlite3

import aiosqlite
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.ciphers import Cipher
from pashe.errors import CipherError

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


class ChaChaCipher(Cipher):
    def __init__(self, key):
        self.aes = ChaCha20Poly1305(key)  # 32 bytes

    def encrypt(self, payload, key, /):
        nonce = os.urandom(12)
        return nonce + self.aes.encrypt(nonce, payload, key)

    def decrypt(self, payload, key, /):
        try:
            return self.aes.decrypt(payload[:12], payload[12:], key)
        except (InvalidTag, ValueError) as error:
            raise CipherError("of another key, or changed since") from error


cache = AsyncCache(AsyncMemoryBackend(), cipher=ChaChaCipher(ChaCha20Poly1305.generate_key()))


@cache(ttl=300, key="email:{user_id}")
async def get_email(user_id: int) -> str:
    user = await fetch_one("SELECT email FROM users WHERE id = ?", user_id)
    return user["email"]
