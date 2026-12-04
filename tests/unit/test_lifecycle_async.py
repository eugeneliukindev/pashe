"""A cache, locks and a rate limiter connect on their first call, and refuse every call once closed, as httpx does."""

from __future__ import annotations

import pytest

from pashe import AsyncLocks, AsyncRateLimiter
from pashe.backends import AsyncMemoryBackend
from pashe.errors import ClosedError
from pashe.limits import SlidingWindow
from tests.harness.helpers import NewAsyncCache, Source


async def test_a_cache_serves_with_no_open(new_async_cache: NewAsyncCache) -> None:
    source = Source()
    cache = new_async_cache()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    first, second = await get_user(1), await get_user(1)

    assert first == second == {"id": 1, "version": 1}


async def test_a_closed_cache_refuses_calls_and_opens_no_more(new_async_cache: NewAsyncCache) -> None:
    source = Source()
    cache = new_async_cache()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await cache.close()

    with pytest.raises(ClosedError, match="is closed"):
        await get_user(1)
    with pytest.raises(ClosedError) as reopened:
        await cache.open()

    assert reopened.value.owner == type(cache).__name__


async def test_a_second_close_does_nothing(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    await cache.close()

    await cache.close()


async def test_a_with_block_opens_and_closes(new_async_cache: NewAsyncCache) -> None:
    source = Source()
    cache = new_async_cache()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    async with cache:
        await get_user(1)

    with pytest.raises(ClosedError):
        await get_user(1)


async def test_closed_locks_and_rate_limiter_refuse_and_leave_the_backend_open() -> None:
    backend = AsyncMemoryBackend()
    locks = AsyncLocks(backend)
    limiter = AsyncRateLimiter(backend)
    await locks.close()
    await limiter.close()

    with pytest.raises(ClosedError):
        await locks.try_lock("job", ttl=30)
    with pytest.raises(ClosedError):
        await limiter.count(SlidingWindow.per_minute(10), "ip")

    await backend.set("k", b"v")
    assert await backend.get("k") == b"v"
