"""What the async memcached backend does as tasks of one loop share it."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.backends import AsyncMemcachedBackend

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@pytest.fixture
async def backend(memcached_address: tuple[str, int]) -> AsyncIterator[AsyncMemcachedBackend]:
    """A backend over the memcached of this test process, closed however the test ends."""
    host, port = memcached_address
    created = AsyncMemcachedBackend(host, port=port)
    yield created
    await created.close()


@pytest.mark.memcached
async def test_async_counts_from_many_tasks_add_up(backend: AsyncMemcachedBackend, key_prefix: str) -> None:
    counts = await asyncio.gather(*(backend.incr(f"{key_prefix}n", 1) for _ in range(50)))

    assert sorted(counts) == list(range(1, 51))
