from pashe import Cache
from pashe.backends import MemoryBackend


cache = Cache(MemoryBackend())


class User:
    id = 1


@cache(ttl=60, key="user:{user}")  # works: key="user:{user.id}"
def get_name(user: User) -> str:
    return "Ada"


try:
    get_name(User())
except TypeError as error:
    assert "no stable text" in str(error)
