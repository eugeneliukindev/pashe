from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError

cache = Cache(MemoryBackend())

try:

    @cache(ttl=60, key="user:{user_id}", tags=["__all"])  # works: tags=["all"]
    def get_user(user_id: int) -> str:
        return "Ada"
except InvalidOptionsError as error:
    assert "starts with '__'" in str(error)
