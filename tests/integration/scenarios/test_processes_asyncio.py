"""Caches that stand for processes of their own over one store, as tasks of one loop: what threads do apart."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from pashe.options import Stampede

if TYPE_CHECKING:
    from pashe import AsyncCache, AsyncCachedFunction
    from tests.harness.helpers import NewAsyncCache


async def test_a_load_stores_nothing_over_an_invalidation_of_another_process(new_async_cache: NewAsyncCache) -> None:
    started, go = asyncio.Event(), asyncio.Event()

    async def load(user_id: int) -> int:
        started.set()
        await go.wait()
        return user_id

    options: dict[str, Any] = {"ttl": 60, "key": "user:{user_id}", "tags": ["users"]}
    loads_here = new_async_cache()(**options)(load)
    elsewhere = new_async_cache()
    reads_elsewhere = elsewhere(**options)(load)

    loading = asyncio.create_task(loads_here(1))
    await started.wait()
    await elsewhere.invalidate_tags("users")
    go.set()
    await loading

    assert await reads_elsewhere.get(1) is None
    assert await loads_here.get(1) is None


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
