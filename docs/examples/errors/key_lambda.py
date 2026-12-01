from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError

cache = Cache(MemoryBackend())

try:
    cache(ttl=60)(lambda user_id: "Ada")  # works: cache(ttl=60, key="user:{user_id}")(...)
except InvalidOptionsError as error:
    assert "every lambda of its module would share its keys" in str(error)
