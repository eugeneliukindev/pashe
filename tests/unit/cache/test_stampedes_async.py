"""Stampedes and the limits of a load: a result refreshes early, a load keeps to its places."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.errors import NotFoundError
from pashe.hooks import CacheStatus
from pashe.options import Load, NotFound, Stampede, XFetch
from tests.harness.helpers import RecordingHook, Source, UserNotFoundError

if TYPE_CHECKING:
    from tests.harness.helpers import Clock, NewAsyncCache


# Stampedes


async def test_refresh_early_refreshes_a_fresh_result_in_its_last_seconds(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    hook = RecordingHook()
    cache = new_async_cache(clock=clock, hooks=[hook])
    source = Source()

    @cache(ttl=60, key="user:{user_id}", stampede=Stampede(refresh_early=10))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 2

    clock.now += 40
    early = await get_user(1)
    clock.now += 15
    due = await get_user(1)
    await cache.close()
    # a closed backend takes no calls
    later = new_async_cache(clock=clock, hooks=[hook])

    @later(ttl=60, key="user:{user_id}", stampede=Stampede(refresh_early=10))
    async def get_user_later(user_id: int) -> dict[str, int]:
        return source(user_id)

    refreshed = await get_user_later(1)

    assert (early["version"], due["version"], refreshed["version"]) == (1, 1, 2)
    assert source.calls == 2
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.HIT, CacheStatus.HIT, CacheStatus.HIT]


@pytest.mark.parametrize(
    ("beta", "refreshes"),
    [
        pytest.param(1e12, 1, id="xfetch-refreshes-early"),
        pytest.param(0, 0, id="off-never-refreshes-early"),
    ],
)
async def test_xfetch_refreshes_a_fresh_result_as_its_paper_says(
    new_async_cache: NewAsyncCache,
    beta: float,
    refreshes: int,
) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, stampede=Stampede(refresh_early=XFetch(beta=beta) if beta else 0))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    # a load of a few microseconds: a beta this large refreshes at once
    await get_user(1)

    user = await get_user(1)
    await cache.close()

    assert user["version"] == 1
    assert source.calls == 1 + refreshes


async def test_jitter_spreads_when_results_expire(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()

    @cache(ttl=100, stampede=Stampede(jitter=0.5))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    for user_id in range(20):
        await get_user(user_id)

    clock.now += 100
    for user_id in range(20):
        await get_user(user_id)

    assert 20 < source.calls < 40


# A hard limit of a load


async def test_the_key_of_a_not_found_starts_with_the_prefix_of_the_cache(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache(prefix="shop:")
    source = Source()
    source.error = UserNotFoundError()

    @cache(ttl=60, key="user:{user_id}", not_found=NotFound(30, on=(UserNotFoundError,)))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pytest.raises(NotFoundError) as raised:
        await get_user(1)

    assert raised.value.key == "shop:user:1"


async def test_a_function_that_calls_itself_loads_within_its_one_slot(new_async_cache: NewAsyncCache) -> None:
    load = Load(max_at_once=1)
    cache = new_async_cache()

    @cache(ttl=60, load=load)
    async def load_depth(node: int) -> int:
        return 0 if node == 0 else 1 + await load_depth(node - 1)

    async with asyncio.timeout(1):
        found = await load_depth(3)

    assert found == 3
