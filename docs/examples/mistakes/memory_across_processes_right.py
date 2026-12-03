import tempfile
from pathlib import Path

from pashe import Cache
from pashe.backends import SQLiteBackend

names = {1: "Ada"}


def cached(cache: Cache):  # the same code, run by each process
    @cache(ttl=300, key="name:{user_id}", tags=["user:{user_id}"])
    def get_name(user_id: int) -> str:
        return names[user_id]

    return get_name


path = Path(tempfile.mkdtemp()) / "cache.db"
first = Cache(SQLiteBackend(path))  # every process of the machine
second = Cache(SQLiteBackend(path))  # or RedisBackend: every machine
