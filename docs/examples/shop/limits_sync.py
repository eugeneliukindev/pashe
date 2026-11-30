import tempfile
from datetime import timedelta
from pathlib import Path

from pashe import Locks, RateLimiter
from pashe.backends import SQLiteBackend
from pashe.ratelimit import FixedWindow, SlidingWindow

backend = SQLiteBackend(Path(tempfile.gettempdir()) / "shop.db")  # every process of the machine
locks = Locks(backend, prefix="shop:")
limiter = RateLimiter(backend, prefix="shop:")

LOGINS = FixedWindow(calls=5, per=900, ban_for=3_600)  # 5 failures in 15 minutes: an hour of ban


def failed_login(email: str) -> None:
    limiter.count(LOGINS, f"login:{email}", fail_open=False)  # raises RateLimitedError


@limiter.limited(SlidingWindow.per_minute(100), key="partner:{partner_id}")
def search_catalogue(partner_id: str, query: str) -> list[str]:
    return [name for name in ("Coffee beans", "Green tea") if query in name]  # your database


def nightly_export() -> bool:
    lock = locks.try_lock("job:nightly-export", ttl=timedelta(minutes=10))
    if lock is None:
        return False  # another process runs it
    with lock:
        return True  # export the orders of the day


def main() -> None:
    failed_login("ada@example.com")
    assert search_catalogue("acme", "tea") == ["Green tea"]
    assert nightly_export()
