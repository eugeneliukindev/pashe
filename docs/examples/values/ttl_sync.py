from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())  # this process alone
sessions = cache.values("sessions", str, ttl=600)  # 10 minutes


def log_in(session: str, user: str, *, remember: bool) -> None:
    sessions.set(session, user, ttl=86_400 if remember else 600)  # the code that writes knows
