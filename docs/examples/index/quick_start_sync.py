from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())


@cache(ttl=300, key="user:{user_id}")
def get_user(user_id: int) -> dict[str, int]:
    return {"id": user_id}  # your query to the database
