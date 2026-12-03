# region a database and another request
import sqlite3
import tempfile
from pathlib import Path

from pashe import Cache
from pashe.backends import MemoryBackend

path = Path(tempfile.mkdtemp()) / "shop.db"
writer = sqlite3.connect(path, isolation_level=None)
writer.executescript("CREATE TABLE users (id INTEGER, name TEXT); INSERT INTO users VALUES (1, 'Ada');")
reader = sqlite3.connect(path, isolation_level=None)  # another request
# endregion

cache = Cache(MemoryBackend())


@cache(ttl=300, key="name:{user_id}", tags=["user:{user_id}"])
def get_name(user_id: int) -> str:
    return reader.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()[0]
