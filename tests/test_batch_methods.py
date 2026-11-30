"""What a batch does with its items besides the call: get, set, refresh and delete."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

import pashe
from pashe.errors import BackendError
from pashe.hooks import CacheStatus
from pashe.options import Fallback, IfError, Stale, Store
from tests.harness.helpers import RecordingHook, batch_function, call

if TYPE_CHECKING:
    from pashe.hooks import Outcome
    from tests.harness.helpers import Clock, NewCache, Side


async def test_get_reads_the_fresh_results_and_loads_nothing(new_process_cache: NewCache) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(new_process_cache(), asked)
    await call(get_items, [1])

    found = await call(get_items.get, [1, 2])

    assert found == {1: 10}
    assert asked == [[1]]


async def test_get_leaves_out_a_result_past_its_ttl(new_process_cache: NewCache, clock: Clock) -> None:
    get_items = batch_function(new_process_cache(clock=clock), [], stale=Stale(if_error=IfError(stale_for=60)))
    await call(get_items, [1])

    clock.now += 61
    found = await call(get_items.get, [1])

    assert found == {}


async def test_get_tells_the_hooks_of_each_item(side: Side) -> None:
    outcomes: list[Outcome] = []
    get_items = batch_function(side.new_cache(hooks=[RecordingHook(outcomes=outcomes)]), [])
    await call(get_items, [1])
    outcomes.clear()

    await call(get_items.get, [1, 2])

    assert [(outcome.key, outcome.status) for outcome in outcomes] == [
        ("item:1", CacheStatus.HIT),
        ("item:2", CacheStatus.MISS),
    ]


async def test_get_finds_nothing_in_no_cache(side: Side) -> None:
    get_items = batch_function(side.new_cache(), [])
    await call(get_items, [1])

    with pashe.no_cache():
        found = await call(get_items.get, [1])

    assert found == {}


async def test_get_gives_a_cached_none_as_the_call_does(side: Side) -> None:
    batch: Any = side.new_cache().batch(ttl=60, key="item:{}")

    def load(ids: list[int]) -> dict[int, int | None]:
        return dict.fromkeys(ids)

    get_items = batch(side.function(load))

    called = await call(get_items, [1])
    found = await call(get_items.get, [1, 2])

    assert called == found == {1: None}


async def test_set_stores_the_results_of_items_without_loading(new_process_cache: NewCache) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(new_process_cache(), asked)

    await call(get_items.set, {1: 11, 2: 22})
    items = await call(get_items, [1, 2, 3])

    assert items == {1: 11, 2: 22, 3: 30}
    assert asked == [[3]]


async def test_set_stores_under_the_tags_of_its_item(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    get_items = batch_function(cache, [], tags=("item:{}",))
    await call(get_items.set, {1: 11, 2: 22})

    await call(cache.invalidate_tags, "item:1")
    items = await call(get_items, [1, 2])

    assert items == {1: 10, 2: 22}


async def test_set_of_a_value_the_policy_refuses_deletes_the_stored_one(side: Side) -> None:
    cache = side.new_cache()
    batch: Any = cache.batch(ttl=60, key="item:{}", store=Store(when=lambda value: value > 0))
    get_items = batch(side.function(lambda ids: dict.fromkeys(ids, 1)))
    await call(get_items, [1, 2])

    await call(get_items.set, {1: 0, 2: 2})

    assert await call(get_items.get, [1, 2]) == {2: 2}


async def test_set_in_a_memo_block_is_what_the_calls_after_it_get(side: Side) -> None:
    get_items = batch_function(side.new_cache(), [])

    with pashe.memo():
        await call(get_items, [1])
        await call(get_items.set, {1: 11})
        items = await call(get_items, [1])

    assert items == {1: 11}


async def test_refresh_loads_every_item_whatever_is_stored(new_process_cache: NewCache) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(new_process_cache(), asked)
    await call(get_items.set, {1: 11})

    refreshed = await call(get_items.refresh, [1, 2])
    items = await call(get_items, [1, 2])

    assert refreshed == items == {1: 10, 2: 20}
    assert asked == [[1, 2]]


async def test_refresh_deletes_the_result_of_an_item_the_function_leaves_out(new_process_cache: NewCache) -> None:
    get_items = batch_function(new_process_cache(), [], left_out=frozenset({2}))
    await call(get_items.set, {1: 11, 2: 22})

    refreshed = await call(get_items.refresh, [1, 2])

    assert refreshed == {1: 10}
    assert await call(get_items.get, [1, 2]) == {1: 10}


async def test_refresh_that_fails_leaves_the_stored_results(new_process_cache: NewCache) -> None:
    errors: list[Exception] = [RuntimeError("down")]
    get_items = batch_function(new_process_cache(), [], errors=errors)
    await call(get_items.set, {1: 11})

    with pytest.raises(RuntimeError, match="down"):
        await call(get_items.refresh, [1])

    assert await call(get_items.get, [1]) == {1: 11}


async def test_refresh_of_no_items_calls_nothing(side: Side) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(side.new_cache(), asked)

    refreshed = await call(get_items.refresh, [])

    assert refreshed == {}
    assert asked == []


async def test_refresh_returns_what_it_loaded_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    get_items = batch_function(side.new_cache(backend), [])
    backend.down = True

    refreshed = await call(get_items.refresh, [1])

    assert refreshed == {1: 10}


async def test_refresh_in_a_memo_block_is_what_the_calls_after_it_get(side: Side) -> None:
    get_items = batch_function(side.new_cache(), [])

    with pashe.memo():
        await call(get_items.set, {1: 11})
        await call(get_items, [1])
        await call(get_items.refresh, [1])
        items = await call(get_items, [1])

    assert items == {1: 10}


async def test_refresh_does_not_store_over_a_set_that_came_while_it_loaded(side: Side) -> None:
    cache = side.new_cache()
    get_items: Any = None

    async def aload(ids: list[int]) -> dict[int, int]:
        await get_items.set({1: 11})
        return dict.fromkeys(ids, 10)

    def load(ids: list[int]) -> dict[int, int]:
        get_items.set({1: 11})
        return dict.fromkeys(ids, 10)

    batch: Any = cache.batch(ttl=60, key="item:{}")
    get_items = batch(aload if side.is_async else load)

    await call(get_items.refresh, [1])

    assert await call(get_items.get, [1]) == {1: 11}


async def test_delete_drops_the_results_and_counts_those_there_were(new_process_cache: NewCache) -> None:
    get_items = batch_function(new_process_cache(), [])
    await call(get_items, [1, 2, 3])

    deleted = await call(get_items.delete, [1, 2, 2, 7])

    assert deleted == 2
    assert await call(get_items.get, [1, 2, 3]) == {3: 30}


async def test_delete_in_a_memo_block_is_seen_by_the_calls_after_it(side: Side) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(side.new_cache(), asked)

    with pashe.memo():
        await call(get_items, [1])
        await call(get_items.delete, [1])
        await call(get_items, [1])

    assert asked == [[1], [1]]


async def test_get_and_set_raise_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    get_items = batch_function(side.new_cache(backend), [])
    backend.down = True

    with pytest.raises(BackendError):
        await call(get_items.get, [1])
    with pytest.raises(BackendError):
        await call(get_items.set, {1: 11})


async def test_get_and_set_take_the_fallback_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    cache = side.new_cache(backend, fallback=Fallback(side.memory()))
    get_items = batch_function(cache, [])
    backend.down = True

    await call(get_items.set, {1: 11})

    assert await call(get_items.get, [1]) == {1: 11}


async def test_a_single_item_is_refused_where_items_are_taken(side: Side) -> None:
    get_items: Any = batch_function(side.new_cache(), [])

    with pytest.raises(TypeError, match="not iterable"):
        await call(get_items.delete, 1)
