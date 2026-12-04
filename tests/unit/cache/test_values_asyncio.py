"""Values found by keys of yours, as asyncio runs them: the calls of tasks at once."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.options import Stampede
from tests.harness.helpers import LOOP_BLOCK_SECONDS

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncCache


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_the_calls_of_one_object_share_a_load(new_async_cache: NewAsyncCache) -> None:
    users = new_async_cache().values("users", int, ttl=60, stampede=Stampede(share_loads=True))
    started = 0
    release = asyncio.Event()

    async def load() -> int:
        nonlocal started
        started += 1
        await release.wait()
        return 1

    calls = [asyncio.create_task(users.get_or_load("user:1", load)) for _ in range(5)]
    await asyncio.sleep(0.01)
    release.set()
    loaded = await asyncio.gather(*calls)

    assert loaded == [1] * 5
    assert started == 1
