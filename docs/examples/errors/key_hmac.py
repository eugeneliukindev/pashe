from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError

cache = Cache(MemoryBackend())

try:

    @cache(ttl=60, key="user:{email:hmac}")  # works with Cache(..., key_secret=...)
    def get_user(email: str) -> str:
        return "Ada"
except InvalidOptionsError as error:
    assert "key_secret" in str(error)
