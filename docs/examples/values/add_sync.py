from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())  # this process alone
reports = cache.values("first_reports", str, ttl=600)
