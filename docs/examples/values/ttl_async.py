from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())  # this process alone
sessions = cache.values("sessions", str, ttl=600)  # 10 minutes


async def log_in(session: str, user: str, *, remember: bool) -> None:
    await sessions.set(session, user, ttl=86_400 if remember else 600)  # the code that writes knows
