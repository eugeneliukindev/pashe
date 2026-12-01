from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError

cache = Cache(MemoryBackend())

try:

    @cache(ttl=60, key="user:{user_id}")
    def get_user(user_id: int) -> "User": ...  # works with User defined above
except InvalidOptionsError as error:
    assert "not defined yet" in str(error)
