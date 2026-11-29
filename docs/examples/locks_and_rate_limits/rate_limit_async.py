# ruff: noqa: F841 - the page shows how to read what is left of the limit
# --8<-- [start:show]
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pashe import AsyncRateLimiter
from pashe.backends import AsyncSQLiteBackend
from pashe.ratelimit import SlidingWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
limiter = AsyncRateLimiter(backend)
ip = "203.0.113.7"  # the address of the client


@dataclass
class Export:
    user_id: int


@limiter.limited(SlidingWindow.per_minute(10), key="user:{user_id}")
async def export(user_id: int) -> Export:
    return Export(user_id)  # the heavy work of yours


async def main() -> None:
    state = await limiter.count(SlidingWindow.per_minute(100), f"ip:{ip}")  # raises RateLimitedError over it
    if state is not None:  # None when the backend fails and the call went through uncounted
        left, resets_in = state.remaining, state.reset_after_seconds


# --8<-- [end:show]
