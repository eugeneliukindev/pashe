from pashe import RateLimiter
from pashe.backends import MemoryBackend
from pashe.limits import FixedWindow

limiter = RateLimiter(MemoryBackend())
logins = FixedWindow(calls=3, per=60)


def client(headers: dict[str, str], peer: str) -> str:
    return headers["x-forwarded-for"].split(",")[0]  # the first address: the client writes it
