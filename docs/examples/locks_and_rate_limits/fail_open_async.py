import tempfile
from pathlib import Path

from pashe import AsyncRateLimiter
from pashe.backends import AsyncSQLiteBackend
from pashe.ratelimit import FixedWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
limiter = AsyncRateLimiter(backend)
logins = FixedWindow(calls=5, per=900, ban_for=3600)  # 5 failures in 15 minutes: an hour of ban


async def failed_login(email: str) -> None:
    await limiter.count(logins, f"login:{email}", fail_open=False)  # a failing backend raises BackendError


@limiter.limited(logins, key="reset:{email}", fail_open=False)
async def reset_password(email: str) -> None: ...


async def main() -> None:
    await failed_login("ada@example.com")
    await reset_password("ada@example.com")
