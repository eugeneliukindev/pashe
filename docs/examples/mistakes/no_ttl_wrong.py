from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())  # no ttl for its functions
