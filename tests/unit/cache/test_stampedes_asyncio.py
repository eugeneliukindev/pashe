"""Stampedes and the limits of a load of an AsyncCache alone: tasks share a load, a timeout cancels it."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.errors import LoadTimeoutError
from pashe.options import Load, Stale, Stampede
from tests.harness.helpers import LOOP_BLOCK_SECONDS

if TYPE_CHECKING:
    from pashe import AsyncCache, AsyncCachedFunction
    from tests.harness.helpers import Clock, NewAsyncCache


# A hard limit of a load


async def test_a_load_past_its_timeout_is_cancelled(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    cancelled = asyncio.Event()

    @cache(ttl=60, load=Load(timeout=0.01))
    async def get_user(user_id: int) -> int:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return user_id

    with pytest.raises(LoadTimeoutError) as raised:
        await get_user(1)

    assert cancelled.is_set()
    assert raised.value.timeout_seconds == 0.01


async def test_a_load_past_its_timeout_answers_stale_if_error(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)
    slow = False

    @cache(ttl=60, stale=Stale(if_error=600), load=Load(timeout=0.01))
    async def get_user(user_id: int) -> int:
        if slow:
            await asyncio.sleep(10)
        return user_id

    await get_user(1)
    clock.now += 61
    slow = True

    assert await get_user(1) == 1


async def test_a_timeout_error_of_the_load_itself_passes_as_it_is(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache(ttl=60, load=Load(timeout=10))
    async def get_user(user_id: int) -> int:
        raise TimeoutError(user_id)

    with pytest.raises(TimeoutError) as raised:
        await get_user(1)

    assert not isinstance(raised.value, LoadTimeoutError)


async def test_a_timeout_counts_the_wait_for_a_place_too(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    release = asyncio.Event()

    @cache(ttl=60, load=Load(max_at_once=1, timeout=0.05))
    async def get_user(user_id: int) -> int:
        await release.wait()
        return user_id

    holder = asyncio.create_task(get_user(1))
    await asyncio.sleep(0)
    with pytest.raises(LoadTimeoutError):
        await get_user(2)

    release.set()
    with pytest.raises(LoadTimeoutError):
        await holder


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_share_loads_shares_one_load_between_tasks(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    started = 0
    release = asyncio.Event()

    @cache(ttl=60, stampede=Stampede(share_loads=True))
    async def get_user(user_id: int) -> int:
        nonlocal started
        started += 1
        await release.wait()
        return user_id

    calls = [asyncio.create_task(get_user(1)) for _ in range(5)]
    await asyncio.sleep(0.01)
    release.set()
    users = await asyncio.gather(*calls)

    assert users == [1] * 5
    assert started == 1


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_a_waiter_loads_when_the_caller_it_waited_for_is_cancelled(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    loads = 0
    loading = asyncio.Event()

    @cache(ttl=60)
    async def get_user(user_id: int) -> int:  # noqa: ARG001 - the argument names the key
        nonlocal loads
        loads += 1
        loading.set()
        await asyncio.sleep(0.05)
        return loads

    first = asyncio.create_task(get_user(1))
    await loading.wait()
    waiter = asyncio.create_task(get_user(1))
    await asyncio.sleep(0)

    first.cancel()
    loaded = await waiter

    assert loaded == 2
    assert await get_user(1) == 2


async def test_lock_for_loads_once_for_all_processes(new_async_cache: NewAsyncCache) -> None:
    loads = 0

    def cached(cache: AsyncCache) -> AsyncCachedFunction[[int], int]:
        @cache(ttl=60, key="user:{user_id}", stampede=Stampede(lock_ttl=5))
        async def get_user(user_id: int) -> int:
            nonlocal loads
            loads += 1
            await asyncio.sleep(0.05)
            return user_id

        return get_user

    first, second = cached(new_async_cache()), cached(new_async_cache())

    users = await asyncio.gather(first(1), second(1))

    assert list(users) == [1, 1]
    assert loads == 1


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_a_call_after_an_invalidation_shares_no_load_started_before_it(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    version = 1
    loading = asyncio.Event()

    @cache(ttl=60, tags=["users"])
    async def get_version() -> int:
        read = version
        loading.set()
        await asyncio.sleep(0.05)
        return read

    before = asyncio.create_task(get_version())
    await loading.wait()
    version = 2
    await cache.invalidate_tags("users")
    after = await get_version()

    assert (await before, after) == (1, 2)


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_a_load_that_started_before_invalidate_is_neither_shared_nor_stored(
    new_async_cache: NewAsyncCache,
) -> None:
    cache = new_async_cache()
    version = 1
    loading = asyncio.Event()

    @cache(ttl=60, key="user:{user_id}")
    async def get_version(user_id: int) -> int:  # noqa: ARG001 - the key names it
        read = version
        loading.set()
        await asyncio.sleep(0.05)
        return read

    before = asyncio.create_task(get_version(1))
    await loading.wait()
    version = 2
    await get_version.delete(1)
    after = await get_version(1)

    assert (await before, after, await get_version(1)) == (1, 2, 2)


async def test_max_at_once_limits_the_loads_at_once(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    running = peak = 0

    @cache(ttl=60, load=Load(max_at_once=1))
    async def get_user(user_id: int) -> int:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        return user_id

    users = await asyncio.gather(*(get_user(user_id) for user_id in range(4)))

    assert users == [0, 1, 2, 3]
    assert peak == 1


async def test_calls_of_a_function_from_tasks_of_its_load_wait_for_no_place(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache(ttl=60, load=Load(max_at_once=1))
    async def count_nodes(depth: int) -> int:
        if depth == 0:
            return 1
        below = await asyncio.gather(count_nodes(depth - 1), count_nodes(0))
        return sum(below)

    nodes = await asyncio.wait_for(count_nodes(2), timeout=5)

    assert nodes == 3
