from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError

cache = Cache(MemoryBackend())

try:

    @cache(ttl=0, key="user:{user_id}")  # works: ttl=60
    def get_user(user_id: int) -> str:
        return "Ada"
except InvalidOptionsError as error:
    assert "ttl is 0 and no Stale window is set" in str(error)
