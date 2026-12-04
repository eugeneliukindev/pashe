from pashe import RateLimiter
from pashe.backends import MemoryBackend
from pashe.limits import FixedWindow

limiter = RateLimiter(MemoryBackend())
logins = FixedWindow(calls=3, per=60)


def client(headers: dict[str, str], peer: str) -> str:
    return peer  # the address your proxy reached you from, as uvicorn --forwarded-allow-ips sets it
