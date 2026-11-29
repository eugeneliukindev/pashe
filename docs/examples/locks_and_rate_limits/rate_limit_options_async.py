# ruff: noqa: F841 - the page shows how to read what is left of the limit
# --8<-- [start:show]
import tempfile
from pathlib import Path

from pashe import AsyncRateLimiter
from pashe.backends import AsyncSQLiteBackend
from pashe.ratelimit import FixedWindow, SlidingWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
limiter = AsyncRateLimiter(backend)

exports = SlidingWindow(
    calls=10,  # calls that pass
    per=60,  # in any span of this many seconds
)
logins = FixedWindow(
    calls=5,  # calls that pass
    per=60,  # per window of this many seconds
    ban_for=300,  # the ban once over it; None: per
)


@limiter.limited(
    exports,  # the limit
    key="user:{user_id}",  # a template; None: one per function
)
async def export(user_id: int) -> None: ...


async def main() -> None:
    state = await limiter.count(
        logins,  # the limit
        "login:ada@example.com",  # what the limit counts
        cost=1,  # how many calls this one counts as
        fail_open=True,  # let calls through a failing backend
    )  # RateLimitedError over the limit
    if state is not None:  # None: the backend failed
        # what is left of the limit, for RateLimit headers
        calls, left, resets_in = state.calls, state.remaining, state.reset_after_seconds
    await export(1)


# --8<-- [end:show]
