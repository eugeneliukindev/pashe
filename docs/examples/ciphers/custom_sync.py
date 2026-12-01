# region imports and a database
import os
import sqlite3

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.ciphers import Cipher
from pashe.errors import CipherError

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


class ChaChaCipher(Cipher):
    def __init__(self, key):
        self.key = ChaCha20Poly1305(key)  # 32 bytes

    def encrypt(self, data, context, /):
        nonce = os.urandom(12)
        return nonce + self.key.encrypt(nonce, data, context)

    def decrypt(self, data, context, /):
        try:
            return self.key.decrypt(data[:12], data[12:], context)
        except (InvalidTag, ValueError) as error:
            raise CipherError("of another key, or changed since") from error


cache = Cache(MemoryBackend(), cipher=ChaChaCipher(ChaCha20Poly1305.generate_key()))


@cache(ttl=300, key="email:{user_id}")
def get_email(user_id: int) -> str:
    user = fetch_one("SELECT email FROM users WHERE id = ?", user_id)
    return user["email"]
