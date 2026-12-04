"""locked of tasks: the calls of an async def function of one key run one at a time."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncLocks


async def test_async_locked_runs_calls_of_one_key_one_at_a_time(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    order: list[str] = []

    @locks.locked(ttl=5)
    async def build(name: str) -> None:
        order.append(name)
        await asyncio.sleep(0.01)
        order.append(name)

    await asyncio.gather(build("a"), build("b"))
    assert order in (["a", "a", "b", "b"], ["b", "b", "a", "a"])
