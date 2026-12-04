"""pashe.memo: the calls of one key in a block answer from the first one, in memory."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pashe
from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from tests.harness.helpers import Source

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncCache


async def test_a_call_in_a_memo_block_reads_the_backend_once() -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend)
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pashe.memo():
        await get_user(1)
        await backend.clear()
        again = await get_user(1)

    assert again == {"id": 1, "version": 1}
    assert source.calls == 1


async def test_a_set_in_a_memo_block_is_what_the_calls_after_it_get(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pashe.memo():
        await get_user(1)
        await get_user.set({"id": 1, "version": 7}, 1)
        user = await get_user(1)

    assert user == {"id": 1, "version": 7}


async def test_an_invalidation_in_a_memo_block_forgets_what_it_kept(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pashe.memo():
        await get_user(1)
        await cache.invalidate_tags("users")
        await get_user(1)

    assert source.calls == 2


async def test_the_calls_after_a_memo_block_read_the_backend() -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend)
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pashe.memo():
        await get_user(1)

    await backend.clear()
    await get_user(1)

    assert source.calls == 2


async def test_a_batch_in_a_memo_block_loads_and_reads_each_item_once() -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend)
    asked: list[list[int]] = []

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    with pashe.memo():
        await get_items([1, 2])
        await backend.clear()
        items = await get_items([1, 2, 3])

    assert items == {1: 10, 2: 20, 3: 30}
    assert asked == [[1, 2], [3]]


async def test_a_batch_inside_no_cache_takes_nothing_from_the_memo(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    asked: list[list[int]] = []

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    with pashe.memo():
        await get_items([1])
        with pashe.no_cache():
            await get_items([1])

    assert asked == [[1], [1]]


async def test_an_invalidation_in_a_memo_block_forgets_the_items_of_a_batch(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    asked: list[list[int]] = []

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    with pashe.memo():
        await get_items([1])
        await get_items.invalidate_all()
        await get_items([1])

    assert asked == [[1], [1]]
