"""A cache, locks and a rate limiter connect on their first call, and refuse every call once closed, as httpx does."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from pashe import AsyncCache, AsyncLocks, AsyncRateLimiter, Cache, Locks, RateLimiter
from pashe.errors import ClosedError
from pashe.limits import SlidingWindow
from tests.harness.helpers import Source, cached_function, call, close

if TYPE_CHECKING:
    from tests.harness.helpers import EitherCache, EitherLimiter, EitherLocks, Side


async def test_a_cache_serves_with_no_open(side: Side) -> None:
    get_user = cached_function(side.new_cache(), Source(), ttl=60)

    first, second = await call(get_user, 1), await call(get_user, 1)

    assert first == second == {"id": 1, "version": 1}


async def test_a_closed_cache_refuses_calls_and_opens_no_more(side: Side) -> None:
    cache = side.new_cache()
    get_user = cached_function(cache, Source(), ttl=60)
    await call(get_user, 1)
    await close(cache)

    with pytest.raises(ClosedError, match="is closed"):
        await call(get_user, 1)
    with pytest.raises(ClosedError) as reopened:
        await call(cache.open)

    assert reopened.value.owner == type(cache).__name__


async def test_a_second_close_does_nothing(side: Side) -> None:
    cache = side.new_cache()
    await close(cache)

    await close(cache)


async def test_a_with_block_opens_and_closes(side: Side) -> None:
    cache: EitherCache = AsyncCache(side.memory()) if side.is_async else Cache(side.memory())  # type: ignore[arg-type]
    get_user = cached_function(cache, Source(), ttl=60)

    if isinstance(cache, AsyncCache):
        async with cache:
            await call(get_user, 1)
    else:
        with cache:
            await call(get_user, 1)

    with pytest.raises(ClosedError):
        await call(get_user, 1)


async def test_closed_locks_and_rate_limiter_refuse_and_leave_the_backend_open(side: Side) -> None:
    backend = side.memory()
    locks: EitherLocks = AsyncLocks(backend) if side.is_async else Locks(backend)  # type: ignore[arg-type]
    limiter: EitherLimiter = AsyncRateLimiter(backend) if side.is_async else RateLimiter(backend)  # type: ignore[arg-type]
    await call(locks.close)
    await call(limiter.close)

    with pytest.raises(ClosedError):
        await call(locks.try_lock, "job", ttl=30)
    with pytest.raises(ClosedError):
        await call(limiter.count, SlidingWindow.per_minute(10), "ip")

    await call(backend.set, "k", b"v")
    assert await call(backend.get, "k") == b"v"
