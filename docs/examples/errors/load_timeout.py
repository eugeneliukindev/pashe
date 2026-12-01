from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError
from pashe.options import Load

cache = Cache(MemoryBackend())

try:

    @cache(ttl=60, key="user:{user_id}", load=Load(timeout=2))  # works on AsyncCache
    def get_user(user_id: int) -> str:
        return "Ada"
except InvalidOptionsError as error:
    assert "a def load cannot be stopped in its thread" in str(error)
