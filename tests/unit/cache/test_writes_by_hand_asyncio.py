"""A write by hand against a load that runs at the same time: what was written stays."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, override

import pytest

import pashe
from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Stale, Stampede
from tests.harness.helpers import asettled, keys_apart

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tests.harness.helpers import Clock, NewAsyncCache

_WRITTEN = {"id": 1, "version": 7}
_LOCK = "__load_lock:user:1"
_LOADED = {"id": 1, "version": 1}


@pytest.mark.parametrize(
    "write",
    [
        pytest.param("set", id="a-set-meanwhile"),
        pytest.param("delete", id="a-delete-meanwhile"),
    ],
)
async def test_a_load_stores_nothing_over_a_write_that_came_while_it_ran(
    new_async_cache: NewAsyncCache, write: str
) -> None:
    get_user, started, go = await _loads_meanwhile(new_async_cache())

    loading = asyncio.create_task(get_user(1))
    await started.wait()
    await (get_user.set(_WRITTEN, 1) if write == "set" else get_user.delete(1))
    go.set()
    loaded = await loading

    assert loaded == _LOADED
    assert await get_user.get(1) == (_WRITTEN if write == "set" else None)


@pytest.mark.parametrize(
    "write",
    [
        pytest.param("set", id="a-set-meanwhile"),
        pytest.param("delete", id="a-delete-meanwhile"),
    ],
)
async def test_a_load_stores_nothing_over_a_write_of_a_batch_that_shares_its_key(
    new_async_cache: NewAsyncCache, write: str
) -> None:
    cache = new_async_cache()
    get_user, started, go = await _loads_meanwhile(cache)

    @cache.batch(ttl=60, key="user:{}")
    async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
        return {user_id: {"id": user_id, "version": 1} for user_id in user_ids}

    loading = asyncio.create_task(get_user(1))
    await started.wait()
    await (get_users.set({1: _WRITTEN}) if write == "set" else get_users.delete([1]))
    go.set()
    await loading

    # each reads its own results alone, by its own tags
    if write == "set":
        assert await get_users.get([1]) == {1: _WRITTEN}
    assert await get_user.get(1) is None


async def test_a_load_stores_nothing_over_a_write_of_values_that_share_its_key(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    get_user, started, go = await _loads_meanwhile(cache)
    users = cache.values("user", dict[str, int], ttl=60)

    loading = asyncio.create_task(get_user(1))
    await started.wait()
    await users.set("1", _WRITTEN)
    go.set()
    await loading

    assert await users.get("1") == _WRITTEN


async def test_a_load_is_stored_when_the_write_that_came_was_of_another_key(new_async_cache: NewAsyncCache) -> None:
    get_user, started, go = await _loads_meanwhile(new_async_cache())
    user_id, other = keys_apart("user:{}")

    loading = asyncio.create_task(get_user(user_id))
    await started.wait()
    await get_user.set(_WRITTEN, other)
    go.set()
    await loading

    assert await get_user.get(user_id) == _LOADED


async def test_a_load_stores_nothing_over_a_write_that_came_while_it_read() -> None:
    backend = _SlowReads()
    get_user, _, go = await _loads_meanwhile(AsyncCache(backend))
    go.set()
    backend.go = read_on = asyncio.Event()

    loading = asyncio.create_task(get_user(1))
    await backend.reading.wait()
    await get_user.set(_WRITTEN, 1)
    read_on.set()
    await loading

    assert await get_user.get(1) == _WRITTEN


async def test_a_call_that_waited_for_a_lock_answers_what_was_written_meanwhile() -> None:
    backend = AsyncMemoryBackend()
    get_user, _, go = await _loads_meanwhile(AsyncCache(backend), stampede=Stampede(lock_ttl=5))
    go.set()
    await backend.set(_LOCK, b"another process")

    waiting = asyncio.create_task(get_user(1))
    await asyncio.sleep(0.02)
    await get_user.set(_WRITTEN, 1)
    await backend.delete(_LOCK)
    answered = await waiting

    assert answered == _WRITTEN
    assert await get_user.get(1) == _WRITTEN


async def test_a_call_after_a_write_shares_no_load_started_before_it(new_async_cache: NewAsyncCache) -> None:
    get_user, started, go = await _loads_meanwhile(new_async_cache())

    loading = asyncio.create_task(get_user(1))
    await started.wait()
    await get_user.set(_WRITTEN, 1)
    answered = await asyncio.wait_for(get_user(1), timeout=1)
    go.set()
    await loading

    assert answered == _WRITTEN


async def test_a_background_refresh_stores_nothing_over_a_write_that_came_while_it_ran(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    cache = new_async_cache(clock=clock)
    get_user, started, go = await _loads_meanwhile(cache, stale=Stale(while_revalidate=600))
    go.set()
    await get_user(1)
    clock.now += 61
    go.clear()
    started.clear()

    await get_user(1)
    await started.wait()
    await get_user.set(_WRITTEN, 1)
    go.set()
    await asettled(cache)

    assert await get_user.get(1) == _WRITTEN


async def test_a_refresh_stores_nothing_over_a_write_that_came_while_it_loaded(new_async_cache: NewAsyncCache) -> None:
    get_user, started, go = await _loads_meanwhile(new_async_cache())

    refreshing = asyncio.create_task(get_user.refresh(1))
    await started.wait()
    await get_user.set(_WRITTEN, 1)
    go.set()
    await refreshing

    assert await get_user.get(1) == _WRITTEN


@pytest.mark.parametrize(
    "batch",
    [
        pytest.param(False, id="function"),
        pytest.param(True, id="batch"),
    ],
)
async def test_a_memo_keeps_no_result_of_a_load_that_a_write_came_over(
    new_async_cache: NewAsyncCache, *, batch: bool
) -> None:
    cache = new_async_cache()
    started, go = asyncio.Event(), asyncio.Event()

    @cache(ttl=60, key="item:{item}")
    async def one(item: int) -> int:
        started.set()
        await go.wait()
        return item

    @cache.batch(ttl=60, key="item:{}")
    async def many(items: list[int]) -> dict[int, int]:
        started.set()
        await go.wait()
        return {item: item for item in items}

    with pashe.memo():
        loading: asyncio.Task[Any] = asyncio.create_task(_call(many, [1]) if batch else _call(one, 1))
        await started.wait()
        await (many.set({1: 7}) if batch else one.set(7, 1))
        go.set()
        await loading
        answered = await (_call(many, [1]) if batch else _call(one, 1))

    assert answered == ({1: 7} if batch else 7)


class _SlowReads(AsyncMemoryBackend):
    """A memory backend whose next read answers with what it held before, after go is set."""

    def __init__(self) -> None:
        super().__init__()

        self.go: asyncio.Event | None = None
        self.reading = asyncio.Event()

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        read = await super().get_many(keys)
        if self.go is not None:
            go, self.go = self.go, None
            self.reading.set()
            await go.wait()
        return read


async def _loads_meanwhile(cache: AsyncCache, **options: Any) -> tuple[Any, asyncio.Event, asyncio.Event]:
    started, go = asyncio.Event(), asyncio.Event()

    @cache(ttl=60, key="user:{user_id}", **options)
    async def get_user(user_id: int) -> dict[str, int]:
        started.set()
        await go.wait()
        return {"id": user_id, "version": 1}

    return get_user, started, go


async def _call(function: Any, argument: object) -> Any:
    return await function(argument)
