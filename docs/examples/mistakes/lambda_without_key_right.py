from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())
get_rate = cache(ttl=60, key="rate:{currency}")(lambda currency: 0.92)  # a key of its own
