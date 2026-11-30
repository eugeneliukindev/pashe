from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())  # this process alone
sessions = cache.values("sessions", str, ttl=600, tags=["session:{key}", "sessions"])
