from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())


@cache(ttl=60, key="user:{user_id}")  # the name of the parameter
def get_user(user_id: int) -> str:
    return "Ada"
