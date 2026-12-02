from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError
from pashe.options import Stampede

cache = Cache(MemoryBackend())

try:

    @cache.batch(ttl=60, key="user:{}", stampede=Stampede(lock_ttl=5))  # works without stampede=
    def get_users(user_ids: list[int]) -> dict[int, str]:
        return {}
except InvalidOptionsError as error:
    assert "it takes no Stampede.lock_ttl" in str(error)
