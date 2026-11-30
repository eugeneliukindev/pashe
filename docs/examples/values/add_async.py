from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())  # this process alone
reports = cache.values("first_reports", str, ttl=600)
