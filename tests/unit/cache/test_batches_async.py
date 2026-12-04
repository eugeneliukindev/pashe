"""Cached batch functions and no_cache: a batch loads only the items it misses, in one call."""

from __future__ import annotations

import pytest

import pashe
from pashe import AsyncCache, AsyncCachedBatchFunction
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError, InvalidOptionsError
from pashe.hooks import CacheStatus, Operation
from pashe.options import Fallback, Stale, Stampede
from tests.harness.helpers import (
    AsyncFailingMemoryBackend,
    Clock,
    NewAsyncCache,
    RecordingHook,
    Source,
    asettled,
    keys_apart,
)


async def test_no_cache_loads_and_stores_what_it_loaded_for_the_calls_after_it(new_async_cache: NewAsyncCache) -> None:
    source = Source()
    cache = new_async_cache()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 2

    with pashe.no_cache():
        refreshed = await get_user(1)
    after = await get_user(1)

    assert refreshed == after == {"id": 1, "version": 2}
    assert source.calls == 2


async def test_get_finds_nothing_in_no_cache(new_async_cache: NewAsyncCache) -> None:
    source = Source()
    cache = new_async_cache()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    with pashe.no_cache():
        found = await get_user.get(1)

    assert found is None


async def test_a_batch_loads_every_item_in_no_cache(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2])

    with pashe.no_cache():
        await get_items([1, 2])
    await get_items([1, 2])

    assert asked == [[1, 2], [1, 2]]


async def test_a_batch_does_not_keep_what_it_loaded_while_an_item_was_deleted(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    asked: list[list[int]] = []
    deleted, other = keys_apart("item:{}")
    get_items: AsyncCachedBatchFunction[int, int]

    async def load_while_deleted(ids: list[int]) -> dict[int, int]:
        if not asked:
            await get_items.delete([deleted])
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    get_items = cache.batch(ttl=60, key="item:{}")(load_while_deleted)

    first = await get_items([deleted, other])
    await get_items([deleted, other])
    await get_items([deleted, other])

    assert first == {deleted: deleted * 10, other: other * 10}
    assert asked == [[deleted, other], [deleted]]


async def test_a_batch_loads_only_the_missing_items(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids if item_id != 3}

    await get_items([1, 2])

    items = await get_items([1, 2, 3])

    assert items == {1: 10, 2: 20}
    assert asked == [[1, 2], [3]]


async def test_invalidate_all_of_a_batch_makes_every_item_load_again(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}")
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2])

    await get_items.invalidate_all()
    await get_items([1, 2])

    assert asked == [[1, 2], [1, 2]]


async def test_a_batch_answers_from_the_fallback_while_the_backend_fails() -> None:
    backend = AsyncFailingMemoryBackend()
    asked: list[list[int]] = []
    async with AsyncCache(backend, fallback=Fallback(AsyncMemoryBackend())) as cache:

        @cache.batch(ttl=60, key="item:{}")
        async def get_items(ids: list[int]) -> dict[int, int]:
            asked.append(ids)
            return {item_id: item_id * 10 for item_id in ids}

        backend.down = True
        await get_items([1, 2])

        items = await get_items([1, 2, 3])

    assert items == {1: 10, 2: 20, 3: 30}
    assert asked == [[1, 2], [3]]


async def test_a_batch_loads_and_reports_while_the_backend_fails() -> None:
    hook = RecordingHook()
    backend = AsyncFailingMemoryBackend()
    asked: list[list[int]] = []
    async with AsyncCache(backend, hooks=[hook]) as cache:

        @cache.batch(ttl=60, key="item:{}")
        async def get_items(ids: list[int]) -> dict[int, int]:
            asked.append(ids)
            return {item_id: item_id * 10 for item_id in ids}

        backend.down = True

        items = [await get_items([1]), await get_items([1])]

    assert items == [{1: 10}] * 2
    assert asked == [[1], [1]]
    assert hook.errors
    assert all(isinstance(event.error, BackendError) for event in hook.errors)


async def test_a_tag_of_an_item_makes_its_batch_result_a_miss(new_async_cache: NewAsyncCache) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache()

    @cache.batch(ttl=60, key="item:{}", tags=("item:{}", "items"))
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2])

    await cache.invalidate_tags("item:1")
    items = await get_items([1, 2])

    assert items == {1: 10, 2: 20}
    assert asked == [[1, 2], [1]]


async def test_a_batch_answers_stale_results_when_its_load_fails(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    hook = RecordingHook()
    error: ConnectionError | None = None
    cache = new_async_cache(clock=clock, hooks=[hook])

    @cache.batch(ttl=60, key="item:{}", stale=Stale(if_error=600))
    async def get_items(ids: list[int]) -> dict[int, int]:
        if error is not None:
            raise error
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2])
    clock.now += 61
    error = ConnectionError("the source is down")

    items = await get_items([1, 2])

    assert items == {1: 10, 2: 20}
    assert [(event.operation, type(event.error)) for event in hook.errors] == [(Operation.LOAD, ConnectionError)]


async def test_a_batch_raises_when_an_item_it_loads_has_no_stale_result(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    error: ConnectionError | None = None
    cache = new_async_cache(clock=clock)

    @cache.batch(ttl=60, key="item:{}", stale=Stale(if_error=600))
    async def get_items(ids: list[int]) -> dict[int, int]:
        if error is not None:
            raise error
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1])
    clock.now += 61
    error = ConnectionError("the source is down")

    with pytest.raises(ConnectionError):
        await get_items([1, 2])


async def test_a_batch_answers_stale_while_revalidate_at_once_and_refreshes_its_items_in_one_load(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    hook = RecordingHook()
    asked: list[list[int]] = []
    cache = new_async_cache(clock=clock, hooks=[hook])

    @cache.batch(ttl=60, key="item:{}", stale=Stale(while_revalidate=600))
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1, 2])
    clock.now += 61

    answered = await get_items([1, 2])
    await asettled(cache)

    assert answered == {1: 10, 2: 20}
    assert asked == [[1, 2], [1, 2]]
    assert hook.statuses[2:] == [CacheStatus.STALE_WHILE_REVALIDATE] * 2


async def test_a_batch_refreshes_early_the_items_in_the_last_seconds_of_their_ttl(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    asked: list[list[int]] = []
    cache = new_async_cache(clock=clock)

    @cache.batch(ttl=60, key="item:{}", stampede=Stampede(refresh_early=10))
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    await get_items([1])
    clock.now += 30
    await get_items([1, 2])
    clock.now += 25

    await get_items([1, 2])
    await asettled(cache)

    # 1 was due at 55 s, 2 not yet: stored at 30 s
    assert asked == [[1], [2], [1]]


async def test_batch_items_must_be_hashable(new_async_cache: NewAsyncCache) -> None:
    async def by_lists(items: list[list[int]]) -> dict[list[int], int]:  # noqa: ARG001 - the signature of a batch function
        return {}

    # mypy refuses items a dict cannot hold as keys; strict mypy fails here if it stops refusing them
    new_async_cache().batch(ttl=60)(by_lists)  # type: ignore[type-var]


async def test_a_batch_that_does_not_return_a_dict_is_refused_at_the_decorator(new_async_cache: NewAsyncCache) -> None:
    async def by_ids(ids: list[int]) -> list[int]:
        return ids

    with pytest.raises(InvalidOptionsError, match=r"by_ids must return dict\[K, R\], not list\[int\]"):
        new_async_cache().batch(ttl=60)(by_ids)  # type: ignore[arg-type]  # the misfit it tests
