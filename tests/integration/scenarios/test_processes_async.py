"""Caches that stand for processes of their own over one store: memory, a Redis and a cluster.

The few scenarios every part of a cache meets its store in: entries, versions of tags, batches, locks and
counters of rate limits. On a cluster their keys fall on several nodes, so one call reads from more
than one of them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from pashe.compressors import GzipCompressor
from pashe.errors import NotFoundError, RateLimitedError
from pashe.limits import FixedWindow, SlidingWindow
from pashe.options import NotFound, Stale
from tests.harness.helpers import Source

if TYPE_CHECKING:
    from tests.harness.helpers import Clock, NewAsyncCache, NewAsyncLimiter, NewAsyncLocks


class UserNotFoundError(LookupError):
    pass


# Entries


async def test_a_second_call_is_answered_from_the_cache(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    first = await get_user(1)
    second = await get_user(1)

    assert first == second == {"id": 1, "version": 1}
    assert source.calls == 1


async def test_a_result_set_in_one_process_answers_in_another(new_async_cache: NewAsyncCache) -> None:
    first, second = new_async_cache(), new_async_cache()
    writer, reader = Source(), Source()

    @first(ttl=60, key="user:{user_id}")
    async def set_user(user_id: int) -> dict[str, int]:
        return writer(user_id)

    @second(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return reader(user_id)

    await set_user.set({"id": 1, "version": 7}, 1)
    user = await get_user(1)

    assert user == {"id": 1, "version": 7}
    assert reader.calls == 0


async def test_invalidate_drops_the_result_for_every_process(new_async_cache: NewAsyncCache) -> None:
    first, second = new_async_cache(), new_async_cache()
    source, other = Source(), Source()

    @first(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    @second(ttl=60, key="user:{user_id}")
    async def drop_user(user_id: int) -> dict[str, int]:
        return other(user_id)

    await get_user(1)

    removed = await drop_user.delete(1)
    await get_user(1)

    assert removed
    assert source.calls == 2


async def test_negative_caching_keeps_a_not_found(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()
    source.error = UserNotFoundError()

    @cache(ttl=60, not_found=NotFound(30, on=(UserNotFoundError,)))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    for _ in range(2):
        with pytest.raises(NotFoundError):
            await get_user(1)

    assert source.calls == 1


async def test_stale_while_revalidate_refreshes_in_the_background(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()

    @cache(ttl=60, stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    clock.now += 61
    source.version = 2

    stale = await get_user(1)
    await cache.close()

    assert stale == {"id": 1, "version": 1}
    assert source.calls == 2


async def test_a_compressed_result_answers_in_another_process(new_async_cache: NewAsyncCache) -> None:
    first, second = new_async_cache(compressor=GzipCompressor()), new_async_cache(compressor=GzipCompressor())
    writer, reader = Source(), Source()

    @first(ttl=60, key="user:{user_id}")
    async def set_user(user_id: int) -> dict[str, int]:
        return writer(user_id)

    @second(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return reader(user_id)

    await set_user.set({"id": 1, "version": 7}, 1)
    user = await get_user(1)

    assert user == {"id": 1, "version": 7}
    assert reader.calls == 0


# Tags


async def test_an_invalidation_reaches_every_process(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    # versions on more than one node of a cluster
    @cache(ttl=60, key="user:{user_id}", tags=["users", "user:{user_id}", "team:admins", "region:eu"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(2)

    await new_async_cache().invalidate_tags("user:1")
    await get_user(1)
    await get_user(2)

    assert source.calls == 3


async def test_every_invalidation_of_a_tag_takes_effect(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await cache.invalidate_tags("users")
    await get_user(1)

    await cache.invalidate_tags("users")
    await get_user(1)

    assert source.calls == 3


# Batches


async def test_a_batch_loads_only_the_missing_items(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    asked: list[list[int]] = []

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2, 3])

    items = await get_items([2, 3, 4, 5])

    assert items == {2: 20, 3: 30, 4: 40, 5: 50}
    assert asked == [[1, 2, 3], [4, 5]]


# Locks and rate limits


async def test_a_lock_held_by_one_process_is_busy_for_another(new_async_locks: NewAsyncLocks) -> None:
    holder, other = new_async_locks(), new_async_locks()
    await holder.try_lock("job", ttl=5)

    lock = await other.try_lock("job", ttl=5)

    assert lock is None


async def test_a_lock_released_by_one_process_is_free_for_another(new_async_locks: NewAsyncLocks) -> None:
    holder, other = new_async_locks(), new_async_locks()
    lock = await holder.try_lock("job", ttl=5)
    assert lock is not None

    async with lock:
        pass

    assert await other.try_lock("job", ttl=5) is not None


async def test_a_rate_limit_counts_the_calls_of_every_process(new_async_limiter: NewAsyncLimiter) -> None:
    first, second = new_async_limiter(), new_async_limiter()
    await first.count(SlidingWindow.per_minute(2), "ip")
    await second.count(SlidingWindow.per_minute(2), "ip")

    with pytest.raises(RateLimitedError):
        await first.count(SlidingWindow.per_minute(2), "ip")


async def test_a_fixed_window_bans_the_calls_of_every_process(new_async_limiter: NewAsyncLimiter) -> None:
    first, second = new_async_limiter(), new_async_limiter()
    limit = FixedWindow(calls=1, per=60, ban_for=120)
    await first.count(limit, "ip")

    with pytest.raises(RateLimitedError) as refused:
        await second.count(limit, "ip")

    assert refused.value.retry_after_seconds == 120
