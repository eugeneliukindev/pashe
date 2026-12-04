from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError

cache = Cache(MemoryBackend())

try:

    @cache(ttl=60, key="user:{usr_id}")  # works: key="user:{user_id}"
    def get_user(user_id: int) -> str:
        return "Ada"
except InvalidOptionsError as error:
    assert "has no such parameter" in str(error)
