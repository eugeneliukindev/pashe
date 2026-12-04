"""Cached batch functions of an AsyncCache alone: a slow load goes on in a task, a lock holds off other processes."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.hooks import CacheStatus
from pashe.options import IfSlow, Stale, Stampede
from tests.harness.helpers import LOOP_BLOCK_SECONDS, RecordingHook, asettled

if TYPE_CHECKING:
    from pashe import AsyncCache, AsyncCachedBatchFunction
    from tests.harness.helpers import Clock, NewAsyncCache


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_a_slow_batch_answers_with_stale_results_and_stores_its_load_later(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    hook = RecordingHook()
    cache = new_async_cache(clock=clock, hooks=[hook])
    version = 0

    @cache.batch(ttl=60, key="item:{}", stale=Stale(if_slow=IfSlow(600, after=0.05)))
    async def get_items(ids: list[int]) -> dict[int, int]:
        if version:
            await asyncio.sleep(0.3)
        return {item_id: item_id * 10 + version for item_id in ids}

    await get_items([1, 2])
    clock.now += 61
    version = 1

    answered = await get_items([1, 2])
    await asettled(cache)
    later = new_async_cache(clock=clock)

    @later.batch(ttl=60, key="item:{}")
    async def read_items(ids: list[int]) -> dict[int, int]:  # noqa: ARG001 - the signature of a batch function
        return {}

    stored = await read_items.get([1, 2])

    assert answered == {1: 10, 2: 20}
    assert hook.statuses[2:] == [CacheStatus.STALE_IF_SLOW] * 2
    assert stored == {1: 11, 2: 21}


async def test_a_batch_under_lock_ttl_loads_once_for_all_processes(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []

    def cached(cache: AsyncCache) -> AsyncCachedBatchFunction[int, int]:
        @cache.batch(ttl=60, key="item:{}", stampede=Stampede(lock_ttl=5))
        async def get_items(ids: list[int]) -> dict[int, int]:
            asked.append(ids)
            await asyncio.sleep(0.05)
            return {item_id: item_id * 10 for item_id in ids}

        return get_items

    first, second = cached(new_async_cache()), cached(new_async_cache())

    answers = await asyncio.gather(first([1, 2]), second([2, 1]))

    assert list(answers) == [{1: 10, 2: 20}, {2: 20, 1: 10}]
    assert asked == [[1, 2]]
