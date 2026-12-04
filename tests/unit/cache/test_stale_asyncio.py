"""Stale results of an AsyncCache alone: a task refreshes them, which a thread could not cancel."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.hooks import Operation
from pashe.options import Stale
from tests.harness.helpers import LOOP_BLOCK_SECONDS, RecordingHook

if TYPE_CHECKING:
    from tests.harness.helpers import Clock, NewAsyncCache


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_a_refresh_in_the_background_slower_than_its_window_still_stores(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    version = 1

    async def load_version() -> int:
        if version > 1:
            await asyncio.sleep(0.2)
        return version

    cache = new_async_cache(clock=clock)

    get_version = cache(ttl=60, stale=Stale(while_revalidate=0.05))(load_version)
    await get_version()
    clock.now += 60.01
    version = 2

    stale = await get_version()
    await cache.close()
    # a closed backend takes no calls
    later = new_async_cache(clock=clock)
    fresh = await later(ttl=60, stale=Stale(while_revalidate=0.05))(load_version)()

    assert (stale, fresh) == (1, 2)


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
# a thread cannot be cancelled: the sync side runs it out
async def test_a_refresh_in_the_background_longer_than_refresh_for_is_cancelled_and_reported(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    hook = RecordingHook()
    version = 1

    async def load_version() -> int:
        if version > 1:
            await asyncio.sleep(1)
        return version

    cache = new_async_cache(clock=clock, hooks=[hook])
    get_version = cache(ttl=60, stale=Stale(while_revalidate=30, refresh_timeout=0.05))(load_version)
    await get_version()
    clock.now += 60.01
    version = 2

    assert await get_version() == 1
    await cache.close()

    assert [(event.operation, type(event.error)) for event in hook.errors] == [(Operation.REFRESH, TimeoutError)]
