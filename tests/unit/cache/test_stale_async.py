"""Stale results of cached functions: they answer while a load refreshes them, fails or is slow."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import pytest

from pashe.hooks import CacheStatus
from pashe.options import IfError, IfSlow, NotFound, Stale
from tests.harness.helpers import Clock, NewAsyncCache, RecordingHook, Source, asettled


async def test_stale_while_revalidate_answers_at_once_and_refreshes(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    hook = RecordingHook()
    cache = new_async_cache(clock=clock, hooks=[hook])
    source = Source()

    @cache(ttl=60, key="user:{user_id}", stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    clock.now += 61
    source.version = 2

    stale = await get_user(1)
    await cache.close()
    # a closed backend takes no calls
    later = new_async_cache(clock=clock, hooks=[hook])

    @later(ttl=60, key="user:{user_id}", stale=Stale(while_revalidate=600))
    async def get_user_later(user_id: int) -> dict[str, int]:
        return source(user_id)

    fresh = await get_user_later(1)

    assert stale == {"id": 1, "version": 1}
    assert fresh == {"id": 1, "version": 2}
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE, CacheStatus.HIT]


async def test_stale_if_error_answers_a_failing_function(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    hook = RecordingHook()
    cache = new_async_cache(clock=clock, hooks=[hook])
    source = Source()

    @cache(ttl=60, stale=Stale(if_error=IfError(600, on=(RuntimeError,))))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    clock.now += 61
    source.error = RuntimeError("down")

    user = await get_user(1)

    assert user == {"id": 1, "version": 1}
    assert hook.statuses[-1] is CacheStatus.STALE_IF_ERROR
    assert isinstance(hook.errors[-1].error, RuntimeError)


@pytest.mark.parametrize(
    "batch",
    [
        pytest.param(False, id="function"),
        pytest.param(True, id="batch"),
    ],
)
async def test_a_stale_result_whose_window_ends_while_the_load_fails_still_answers(
    new_async_cache: NewAsyncCache,
    clock: Clock,
    *,
    batch: bool,
) -> None:
    cache = new_async_cache(clock=clock)
    fails = False

    async def load_one(item: int) -> int:
        if fails:
            clock.now += 600
            msg = "down"
            raise RuntimeError(msg)
        return item

    async def load_many(items: list[int]) -> dict[int, int]:
        return {item: await load_one(item) for item in items}

    decorator: Any = cache.batch if batch else cache
    function: Any = load_many if batch else load_one
    get_items = decorator(ttl=60, stale=Stale(if_error=600))(function)
    asked: Any = [1] if batch else 1
    expected: Any = {1: 1} if batch else 1
    await get_items(asked)
    clock.now += 61
    fails = True

    answered = await get_items(asked)

    assert answered == expected


async def test_stale_if_error_lets_other_errors_through(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()

    @cache(ttl=60, stale=Stale(if_error=IfError(600, on=(RuntimeError,))))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    clock.now += 61
    source.error = ValueError("not a event it answers")

    with pytest.raises(ValueError, match="not a event"):
        await get_user(1)


async def test_stale_if_slow_answers_while_the_load_goes_on(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    hook = RecordingHook()
    slow = False
    cache = new_async_cache(hooks=[hook], clock=clock)

    @cache(ttl=60, stale=Stale(if_slow=IfSlow(600, after=0.05)))
    async def get_user(user_id: int) -> int:
        if slow:
            await asyncio.sleep(0.3)
        return user_id * 10 + int(slow)

    await get_user(1)
    clock.now += 61
    slow = True

    stale = await get_user(1)
    await asettled(cache)
    fresh = await get_user(1)

    assert (stale, fresh) == (10, 11)
    assert hook.statuses[1] is CacheStatus.STALE_IF_SLOW


async def test_stale_if_error_takes_a_timedelta(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()

    @cache(ttl=timedelta(seconds=10), stale=Stale(if_error=timedelta(minutes=1)))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    clock.now += 30
    source.error = RuntimeError("the source is down")

    user = await get_user(1)

    assert user == {"id": 1, "version": 1}


def test_one_error_stands_for_a_tuple_of_it() -> None:
    assert IfError(60, on=KeyError) == IfError(60, on=(KeyError,))
    assert NotFound(60, on=KeyError) == NotFound(60, on=(KeyError,))
