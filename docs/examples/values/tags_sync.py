from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())  # this process alone
sessions = cache.values("sessions", str, ttl=600, tags=["session:{key}", "sessions"])
