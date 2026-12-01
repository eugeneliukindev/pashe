from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import EntryError

backend = MemoryBackend()
cache = Cache(backend)


@cache(ttl=60, key="user:{user_id}", tags=["users"])
def get_user(user_id: int) -> dict:
    return {"id": user_id}


backend.set("__tag:users", b"4 2")  # another service wrote over the version of a tag
try:
    get_user(1)
except EntryError as error:
    print(error)
