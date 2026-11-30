import tempfile
from datetime import timedelta
from pathlib import Path

from pashe import AsyncLocks, AsyncRateLimiter
from pashe.backends import AsyncSQLiteBackend
from pashe.ratelimit import FixedWindow, SlidingWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "shop.db")  # every process of the machine
locks = AsyncLocks(backend, prefix="shop:")
limiter = AsyncRateLimiter(backend, prefix="shop:")

LOGINS = FixedWindow(calls=5, per=900, ban_for=3_600)  # 5 failures in 15 minutes: an hour of ban


async def failed_login(email: str) -> None:
    await limiter.count(LOGINS, f"login:{email}", fail_open=False)  # raises RateLimitedError


@limiter.limited(SlidingWindow.per_minute(100), key="partner:{partner_id}")
async def search_catalogue(partner_id: str, query: str) -> list[str]:
    return [name for name in ("Coffee beans", "Green tea") if query in name]  # your database


async def nightly_export() -> bool:
    lock = await locks.try_lock("job:nightly-export", ttl=timedelta(minutes=10))
    if lock is None:
        return False  # another process runs it
    async with lock:
        return True  # export the orders of the day


async def main() -> None:
    await failed_login("ada@example.com")
    assert await search_catalogue("acme", "tea") == ["Green tea"]
    assert await nightly_export()
