"""What a batch does with its items besides the call: get, set, refresh and delete."""

from __future__ import annotations

import pytest

import pashe
from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError
from pashe.hooks import CacheStatus
from pashe.options import Fallback, Stale, Store
from tests.harness.helpers import AsyncFailingMemoryBackend, Clock, NewAsyncCache, RecordingHook


async def test_get_reads_the_fresh_results_and_loads_nothing(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1])

    found = await get_items.get([1, 2])

    assert found == {1: 10}
    assert asked == [[1]]


async def test_get_leaves_out_a_result_past_its_ttl(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)

    @cache.batch(ttl=60, key="item:{}", stale=Stale(if_error=60))
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1])

    clock.now += 61
    found = await get_items.get([1])

    assert found == {}


async def test_get_tells_the_hooks_of_each_item(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache = new_async_cache(hooks=[hook])

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1])
    hook.events.clear()

    await get_items.get([1, 2])

    assert [(event.key, event.status) for event in hook.events] == [
        ("item:1", CacheStatus.HIT),
        ("item:2", CacheStatus.MISS),
    ]


async def test_get_finds_nothing_in_no_cache(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1])

    with pashe.no_cache():
        found = await get_items.get([1])

    assert found == {}


async def test_get_gives_a_cached_none_as_the_call_does(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int | None]:
        return dict.fromkeys(ids)

    called = await get_items([1])
    found = await get_items.get([1, 2])

    assert called == found == {1: None}


async def test_set_stores_the_results_of_items_without_loading(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items.set({1: 11, 2: 22})
    items = await get_items([1, 2, 3])

    assert items == {1: 11, 2: 22, 3: 30}
    assert asked == [[3]]


async def test_set_stores_under_the_tags_of_its_item(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}", tags=("item:{}",))
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    await get_items.set({1: 11, 2: 22})

    await cache.invalidate_tags("item:1")
    items = await get_items([1, 2])

    assert items == {1: 10, 2: 22}


async def test_set_of_a_value_the_policy_refuses_deletes_the_stored_one(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}", store=Store(when=lambda value: value > 0))
    async def get_items(ids: list[int]) -> dict[int, int]:
        return dict.fromkeys(ids, 1)

    await get_items([1, 2])

    await get_items.set({1: 0, 2: 2})

    assert await get_items.get([1, 2]) == {2: 2}


async def test_set_in_a_memo_block_is_what_the_calls_after_it_get(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    with pashe.memo():
        await get_items([1])
        await get_items.set({1: 11})
        items = await get_items([1])

    assert items == {1: 11}


async def test_refresh_loads_every_item_whatever_is_stored(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items.set({1: 11})

    refreshed = await get_items.refresh([1, 2])
    items = await get_items([1, 2])

    assert refreshed == items == {1: 10, 2: 20}
    assert asked == [[1, 2]]


async def test_refresh_deletes_the_result_of_an_item_the_function_leaves_out(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids if item_id != 2}

    await get_items.set({1: 11, 2: 22})

    refreshed = await get_items.refresh([1, 2])

    assert refreshed == {1: 10}
    assert await get_items.get([1, 2]) == {1: 10}


async def test_refresh_that_fails_leaves_the_stored_results(new_async_cache: NewAsyncCache) -> None:
    error = RuntimeError("down")
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:  # noqa: ARG001 - the signature of a batch function
        raise error

    await get_items.set({1: 11})

    with pytest.raises(RuntimeError, match="down"):
        await get_items.refresh([1])

    assert await get_items.get([1]) == {1: 11}


async def test_refresh_of_no_items_calls_nothing(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    refreshed = await get_items.refresh([])

    assert refreshed == {}
    assert asked == []


async def test_refresh_returns_what_it_loaded_while_the_backend_fails() -> None:
    backend = AsyncFailingMemoryBackend()
    async with AsyncCache(backend) as cache:

        @cache.batch(ttl=60, key="item:{}")
        async def get_items(ids: list[int]) -> dict[int, int]:
            return {item_id: item_id * 10 for item_id in ids}

        backend.down = True

        refreshed = await get_items.refresh([1])

    assert refreshed == {1: 10}


async def test_refresh_in_a_memo_block_is_what_the_calls_after_it_get(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    with pashe.memo():
        await get_items.set({1: 11})
        await get_items([1])
        await get_items.refresh([1])
        items = await get_items([1])

    assert items == {1: 10}


async def test_refresh_does_not_store_over_a_set_that_came_while_it_loaded(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        await get_items.set({1: 11})
        return dict.fromkeys(ids, 10)

    await get_items.refresh([1])

    assert await get_items.get([1]) == {1: 11}


async def test_delete_drops_the_results_and_counts_those_there_were(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2, 3])

    deleted = await get_items.delete([1, 2, 2, 7])

    assert deleted == 2
    assert await get_items.get([1, 2, 3]) == {3: 30}


async def test_delete_in_a_memo_block_is_seen_by_the_calls_after_it(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    with pashe.memo():
        await get_items([1])
        await get_items.delete([1])
        await get_items([1])

    assert asked == [[1], [1]]


async def test_get_and_set_raise_while_the_backend_fails() -> None:
    backend = AsyncFailingMemoryBackend()
    async with AsyncCache(backend) as cache:

        @cache.batch(ttl=60, key="item:{}")
        async def get_items(ids: list[int]) -> dict[int, int]:
            return {item_id: item_id * 10 for item_id in ids}

        backend.down = True

        with pytest.raises(BackendError):
            await get_items.get([1])
        with pytest.raises(BackendError):
            await get_items.set({1: 11})


async def test_get_and_set_take_the_fallback_while_the_backend_fails() -> None:
    backend = AsyncFailingMemoryBackend()
    async with AsyncCache(backend, fallback=Fallback(AsyncMemoryBackend())) as cache:

        @cache.batch(ttl=60, key="item:{}")
        async def get_items(ids: list[int]) -> dict[int, int]:
            return {item_id: item_id * 10 for item_id in ids}

        backend.down = True

        await get_items.set({1: 11})

        assert await get_items.get([1]) == {1: 11}


async def test_a_single_item_is_refused_where_items_are_taken(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        return {item_id: item_id * 10 for item_id in ids}

    with pytest.raises(TypeError, match="not iterable"):
        await get_items.delete(1)  # type: ignore[arg-type]  # the misfit it tests
