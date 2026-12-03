from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend(), ttl=60)  # the ttl of every function that gives none


@cache(key="user:{user_id}")
def get_user(user_id: int) -> str:
    return "Ada"
