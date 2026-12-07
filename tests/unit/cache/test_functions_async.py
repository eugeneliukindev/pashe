"""Cached functions: when a stored result answers and when the function runs."""

from __future__ import annotations

import enum
import functools
import warnings
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, override

import pytest

from pashe import AsyncCache, AsyncCachedFunction, AsyncLocks, AsyncRateLimiter
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend, AsyncSQLiteBackend
from pashe.compressors import Compressor, GzipCompressor
from pashe.contrib.msgspec import MsgspecJSONCodec
from pashe.errors import EntryTooLargeError, InvalidOptionsError, NotFoundError, OneProcessWarning
from pashe.hooks import CacheStatus, Operation
from pashe.limits import SlidingWindow
from pashe.options import (
    Backoff,
    Fallback,
    IfError,
    IfSlow,
    Load,
    NotFound,
    Stale,
    Stampede,
    Store,
    XFetch,
)
from tests.harness.helpers import RecordingHook, Source, UserNotFoundError, json_codecs

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pashe.codecs import Codec
    from tests.harness.helpers import Clock, NewAsyncCache, NewAsyncLimiter, NewAsyncLocks


class Color(enum.Enum):
    RED = 1


@dataclass
class User:
    id: int
    name: str


# Hits and the TTL


async def test_a_second_call_is_answered_from_the_cache(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache = new_async_cache(hooks=[hook])
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    first = await get_user(42)
    second = await get_user(42)

    assert first == second == {"id": 42, "version": 1}
    assert source.calls == 1
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.HIT]
    assert hook.events[0].key == "user:42"


async def test_other_arguments_load_results_of_their_own(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    users = [await get_user(1), await get_user(2)]

    assert users == [{"id": 1, "version": 1}, {"id": 2, "version": 1}]
    assert source.calls == 2


@pytest.mark.parametrize(
    "ttl",
    [
        pytest.param(90, id="seconds-as-int"),
        pytest.param(90.0, id="seconds-as-float"),
        pytest.param(timedelta(seconds=90), id="timedelta"),
    ],
)
@pytest.mark.parametrize(
    ("elapsed", "loads"),
    [
        pytest.param(89, 1, id="before-the-ttl-ends-answers"),
        pytest.param(91, 2, id="after-the-ttl-ends-loads-again"),
    ],
)
async def test_a_result_answers_until_its_ttl_ends(
    new_async_cache: NewAsyncCache,
    clock: Clock,
    ttl: float | timedelta,
    elapsed: float,
    loads: int,
) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()

    @cache(ttl=ttl)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    clock.now += elapsed
    await get_user(1)

    assert source.calls == loads


@pytest.mark.parametrize(
    "elapsed",
    [pytest.param(elapsed, id=f"{elapsed}-seconds-after-the-load") for elapsed in range(55, 62)],
)
async def test_the_seconds_left_agree_with_the_status_as_the_ttl_ends(
    new_async_cache: NewAsyncCache,
    elapsed: float,
) -> None:
    hook = RecordingHook()
    ticking = _TickingClock()
    cache = new_async_cache(clock=ticking, hooks=[hook])
    source = Source()

    @cache(ttl=60, key="user:{user_id}", stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    ticking.now += elapsed
    await get_user(1)

    left = hook.events[1].fresh_seconds_left
    assert left is not None
    assert (left > 0) is (hook.events[1].status is CacheStatus.HIT)
    assert hook.events[0].fresh_seconds_left == pytest.approx(60, abs=10)


@pytest.mark.parametrize(
    ("elapsed", "loads"),
    [
        pytest.param(4, 1, id="before-the-ttl-of-the-result-ends-answers"),
        pytest.param(6, 2, id="after-the-ttl-of-the-result-ends-loads-again"),
    ],
)
async def test_a_ttl_from_the_result(
    new_async_cache: NewAsyncCache,
    clock: Clock,
    elapsed: float,
    loads: int,
) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()

    @cache(ttl=lambda user: timedelta(seconds=5 * user["version"]))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    clock.now += elapsed
    await get_user(1)

    assert source.calls == loads


async def test_a_negative_ttl_from_the_result_is_not_stored_and_reported(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache = new_async_cache(hooks=[hook])
    source = Source()

    @cache(ttl=lambda _user: -1)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(1)

    assert source.calls == 2
    assert [type(event.error) for event in hook.errors] == [InvalidOptionsError, InvalidOptionsError]


async def test_a_result_too_large_for_the_backend_answers_and_is_reported() -> None:
    hook = RecordingHook()
    cache = AsyncCache(AsyncMemoryBackend(max_bytes=110), hooks=[hook])
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    assert await get_user(1) == {"id": 1, "version": 1}

    assert [(event.operation, type(event.error)) for event in hook.errors] == [(Operation.SET, EntryTooLargeError)]


async def test_a_call_answers_when_the_version_of_its_tag_is_too_large_for_the_backend() -> None:
    hook = RecordingHook()
    cache = AsyncCache(AsyncMemoryBackend(max_bytes=500), hooks=[hook])
    source = Source()

    @cache(ttl=60, tags=["a" * 500])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    assert await get_user(1) == {"id": 1, "version": 1}
    assert await get_user.refresh(1) == {"id": 1, "version": 1}

    assert source.calls == 2
    assert {(event.operation, type(event.error)) for event in hook.errors} == {(Operation.GET, EntryTooLargeError)}


async def test_a_batch_answers_when_the_version_of_its_tag_is_too_large_for_the_backend() -> None:
    hook = RecordingHook()
    cache = AsyncCache(AsyncMemoryBackend(max_bytes=500), hooks=[hook])
    asked: list[list[int]] = []

    @cache.batch(ttl=60, key="item:{}", tags=["a" * 500])
    async def get_items(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    first = await get_items([1, 2])
    again = await get_items([1, 2])

    assert first == again
    assert asked == [[1, 2], [1, 2]]
    assert {(event.operation, type(event.error)) for event in hook.errors} == {(Operation.GET_MANY, EntryTooLargeError)}


# set, refresh and delete


async def test_set_stores_a_result_without_loading(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user.set({"id": 1, "version": 7}, 1)

    assert await get_user(1) == {"id": 1, "version": 7}
    assert source.calls == 0


async def test_refresh_loads_and_stores_whatever_is_stored(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 3

    refreshed = await get_user.refresh(1)

    assert refreshed == {"id": 1, "version": 3}
    assert await get_user(1) == {"id": 1, "version": 3}
    assert source.calls == 2


async def test_a_refresh_after_a_change_by_hand_stores_what_it_loaded(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user.delete(2)
    source.version = 3

    await get_user.refresh(1)

    assert await get_user(1) == {"id": 1, "version": 3}
    assert source.calls == 2


async def test_a_refresh_the_policy_does_not_store_drops_the_old_result(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, store=Store(when=lambda user: user["version"] == 1))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 2

    await get_user.refresh(1)

    assert await get_user(1) == {"id": 1, "version": 2}
    assert source.calls == 3


async def test_delete_drops_the_result(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    removed = await get_user.delete(1)

    assert removed
    await get_user(1)
    assert source.calls == 2


async def test_delete_of_a_missing_result_answers_false(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    removed = await get_user.delete(1)

    assert not removed


async def test_invalidate_all_of_a_function_makes_every_result_load_again(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(2)

    await get_user.invalidate_all()
    await get_user(1)
    await get_user(2)

    assert source.calls == 4


async def test_invalidate_all_spares_a_function_of_the_same_name_with_another_key(
    new_async_cache: NewAsyncCache,
) -> None:
    cache = new_async_cache()
    users, admins = Source(), Source()

    # one factory makes both: one __qualname__, two key templates
    def cached(source: Source, key: str) -> AsyncCachedFunction[[int], dict[str, int]]:
        @cache(ttl=60, key=key)
        async def get_user(user_id: int) -> dict[str, int]:
            return source(user_id)

        return get_user

    get_user, get_admin = cached(users, "user:{user_id}"), cached(admins, "admin:{user_id}")
    await get_user(1)
    await get_admin(1)

    await get_user.invalidate_all()
    await get_user(1)
    await get_admin(1)

    assert (users.calls, admins.calls) == (2, 1)


async def test_invalidate_all_of_a_cache_makes_every_result_load_again(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await cache.invalidate_all()
    await get_user(1)
    await get_user(1)

    assert source.calls == 2


async def test_delete_all_removes_the_entries_and_keeps_the_keys_of_the_cache() -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend, prefix="shop:")
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(2)

    removed = await cache.delete_all()

    assert removed == 2
    assert await backend.get("shop:user:1") is None
    assert await backend.get("shop:__tag:__all") is not None


async def test_delete_all_starting_with_removes_those_entries_alone(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    users, orders = Source(), Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return users(user_id)

    @cache(ttl=60, key="order:{order_id}")
    async def get_order(order_id: int) -> dict[str, int]:
        return orders(order_id)

    await get_user(1)
    await get_order(1)

    removed = await cache.delete_all(starting_with="user:")
    await get_user(1)
    await get_order(1)

    assert removed == 1
    assert (users.calls, orders.calls) == (2, 1)


async def test_delete_all_over_a_near_cache_drops_its_copies() -> None:
    cache = AsyncCache(AsyncNearCacheBackend(AsyncMemoryBackend(), AsyncMemoryBackend()))
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    deleted = await cache.delete_all()
    await get_user(1)

    assert (deleted, source.calls) == (1, 2)


async def test_delete_all_refuses_the_keys_of_the_cache_own(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    with pytest.raises(InvalidOptionsError, match="the keys of the cache's own"):
        await cache.delete_all(starting_with="__lock:")


def test_a_tag_that_starts_as_a_tag_of_pashe_is_refused(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        cache(ttl=60, tags=["__all"])


# By hand


async def test_get_of_a_cached_function_reads_without_loading(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    missing = await get_user.get(1)
    await get_user(1)

    cached = await get_user.get(1)

    assert missing is None
    assert cached == {"id": 1, "version": 1}
    assert source.calls == 1


# Errors of the function


async def test_negative_caching_keeps_a_not_found(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache = new_async_cache(hooks=[hook])
    source = Source()
    source.error = UserNotFoundError()

    @cache(ttl=60, not_found=NotFound(30, on=(UserNotFoundError,)))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pytest.raises(NotFoundError) as loaded:
        await get_user(1)
    with pytest.raises(NotFoundError) as cached:
        await get_user(1)

    assert isinstance(loaded.value.__cause__, UserNotFoundError)
    assert cached.value.__cause__ is None
    assert source.calls == 1
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.NOT_FOUND]


async def test_a_not_found_is_asked_again_after_its_ttl(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    cache = new_async_cache(clock=clock)
    source = Source()
    source.error = UserNotFoundError()

    @cache(ttl=60, not_found=NotFound(30, on=(UserNotFoundError,)))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pytest.raises(NotFoundError):
        await get_user(1)
    source.error = None

    clock.now += 31
    user = await get_user(1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 2


async def test_errors_of_the_function_are_not_cached(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()
    source.error = RuntimeError("source is down")

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await get_user(1)

    assert source.calls == 2


# What is stored, and how


async def test_store_when_skips_the_results_it_refuses(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, store=Store(when=lambda user: user["version"] > 1))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(1)

    assert source.calls == 2


@pytest.mark.parametrize(
    ("max_bytes", "loads"),
    [
        pytest.param(8, 2, id="a-result-over-it-is-not-stored"),
        pytest.param(1024, 1, id="a-result-under-it-is-stored"),
    ],
)
async def test_store_max_bytes_skips_a_larger_result(
    new_async_cache: NewAsyncCache,
    max_bytes: int,
    loads: int,
) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, store=Store(max_bytes=max_bytes))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(1)

    assert source.calls == loads


async def test_a_changed_value_type_makes_old_entries_misses(new_async_cache: NewAsyncCache) -> None:
    loads: list[str] = []

    async def before() -> _Before:
        loads.append("before")
        return _Before("ann")

    async def after() -> _After:
        loads.append("after")
        return _After("ann", "ann@example.com")

    deploys = [before, after, after]

    for function in deploys:
        cache = new_async_cache(codec=MsgspecJSONCodec())
        await cache(ttl=60, key="user")(function)()

    assert loads == ["before", "after"]


async def test_a_type_alias_whose_value_changed_makes_its_stored_results_a_miss(
    new_async_cache: NewAsyncCache,
) -> None:
    async def get_before(result_id: int) -> object:
        return [result_id]

    async def get_after(result_id: int) -> object:
        return {"id": result_id}

    get_before.__annotations__["return"] = _Deploy.Result
    get_after.__annotations__["return"] = _NextDeploy.Result
    await new_async_cache()(ttl=60, key="result:{result_id}")(get_before)(1)

    found = await new_async_cache()(ttl=60, key="result:{result_id}")(get_after)(1)

    assert found == {"id": 1}


async def test_a_function_without_a_return_annotation_is_cached(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    calls = 0

    async def get_user(user_id):  # type: ignore[no-untyped-def]  # noqa: ANN001, ANN202 - what the test is about
        nonlocal calls
        calls += 1
        return {"id": user_id}

    cached = cache(ttl=60)(get_user)

    users = [await cached(1), await cached(1)]

    assert users == [{"id": 1}] * 2
    assert calls == 1


async def test_a_miss_answers_with_the_result_itself(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    user = {"id": 1}
    users = {1: user}

    async def get_user(user_id: int) -> dict[str, int]:
        return users[user_id]

    cached = cache(ttl=60)(get_user)

    first, second = await cached(1), await cached(1)

    assert first is user
    assert second == user


async def test_typed_results_read_back_as_their_type(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache(codec=MsgspecJSONCodec())

    @cache(ttl=60)
    async def get_user(user_id: int) -> User:
        return User(user_id, "Ann")

    await get_user(1)
    user = await get_user(1)

    assert user == User(1, "Ann")


async def test_a_compressor_shrinks_what_is_stored() -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend, compressor=GzipCompressor())

    @cache(ttl=60, key="text")
    async def text() -> str:
        return "pashe " * 1000

    loaded = await text()
    cached = await text()

    stored = await backend.get("text")
    assert loaded == cached == "pashe " * 1000
    assert stored is not None
    assert len(stored) < 1000


async def test_tags_and_rate_limits_work_beside_a_compressor(
    new_async_cache: NewAsyncCache,
    new_async_limiter: NewAsyncLimiter,
) -> None:
    cache, limiter = new_async_cache(compressor=GzipCompressor()), new_async_limiter()
    loads = 0

    @cache(ttl=60, tags=["answers"])
    async def answer() -> int:
        nonlocal loads
        loads += 1
        return 42

    await answer()
    await cache.invalidate_tags("answers")
    await answer()
    state = await limiter.count(SlidingWindow.per_second(5), "api")

    assert loads == 2
    assert state is not None
    assert state.remaining == 4


async def test_an_entry_of_the_format_before_is_a_miss() -> None:
    backend, source = AsyncMemoryBackend(), Source()
    cache = AsyncCache(backend)

    @cache(ttl=60, key="user")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    # as pashe wrote it before the payload had a flag
    await backend.set("user", b"\x02" + b"\x00" * 19 + b'{"id": 1}')

    await get_user(1)

    assert source.calls == 1


class _Growing(Compressor):
    """A compressor whose output is longer than what it was given, as gzip makes of a short value."""

    @property
    @override
    def min_bytes(self) -> int:
        return 0

    @override
    def compress(self, data: bytes, /) -> bytes:
        return data + b"padding"

    @override
    def decompress(self, data: bytes, /) -> bytes:
        return data.removesuffix(b"padding")


@pytest.mark.parametrize(
    ("compressor", "value", "compressed"),
    [
        pytest.param(GzipCompressor(min_bytes=100), "a", False, id="shorter-than-min-bytes-stays-plain"),
        pytest.param(GzipCompressor(min_bytes=100), "a" * 1000, True, id="from-min-bytes-is-compressed"),
        pytest.param(_Growing(), "a" * 1000, False, id="a-compression-that-would-grow-stays-plain"),
    ],
)
async def test_a_value_is_compressed_from_min_bytes_and_only_if_it_shrinks(
    compressor: Compressor,
    value: str,
    *,
    compressed: bool,
) -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend, compressor=compressor)

    @cache(ttl=60, key="k")
    async def load() -> str:
        return value

    await load()

    raw = await backend.get("k")
    assert raw is not None
    assert raw.endswith(f'"{value}"'.encode()) is not compressed
    assert await load() == value


# Templates


async def test_methods_are_cached_without_self_in_the_key(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    loads = 0

    class Users:
        @cache(ttl=60)
        async def get(self, user_id: int) -> int:
            nonlocal loads
            loads += 1
            return user_id

    await Users().get(1)
    await Users().get(1)

    assert loads == 1
    assert await Users().get.delete(1)


async def test_a_parameter_named_cls_is_a_part_of_the_key(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache(ttl=60)
    async def by_class(cls: str) -> str:
        return cls

    answers = [await by_class("a"), await by_class("b")]

    assert answers == ["a", "b"]


async def test_an_enum_and_its_value_have_keys_of_their_own(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache(ttl=60)
    async def describe(color: Color | int) -> str:
        return str(color)

    answers = [await describe(Color.RED), await describe(1)]

    assert answers == ["Color.RED", "1"]


async def test_the_default_key_refuses_arguments_without_a_stable_repr(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    @cache(ttl=60)
    async def count(items: object) -> int:
        return len(str(items))

    with pytest.raises(TypeError, match="key="):
        await count(object())


# Options


@pytest.mark.parametrize(
    "codec",
    [pytest.param(codec, id=type(codec).__name__.removesuffix("Codec").lower()) for codec in json_codecs()],
)
def test_a_return_type_json_reads_back_as_another_is_refused_at_the_decorator(
    new_async_cache: NewAsyncCache,
    codec: Codec,
) -> None:
    cache = new_async_cache(codec=codec, compressor=GzipCompressor())

    async def get_plan(plan_id: int) -> _Plan:
        return _Plan(plan_id)

    with pytest.raises(InvalidOptionsError, match="reads _Plan back as another type"):
        cache(ttl=60)(get_plan)


def test_a_return_type_not_defined_yet_is_refused_at_the_decorator(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    async def get_plan(plan_id: int) -> _Later:  # type: ignore[name-defined]  # noqa: F821 - the name it tests
        return _Plan(plan_id)

    with pytest.raises(InvalidOptionsError, match="annotated with _Later, which is not defined yet"):
        cache(ttl=60)(get_plan)


async def test_a_codec_that_rebuilds_the_type_takes_it(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache(codec=MsgspecJSONCodec())

    async def get_plan(plan_id: int) -> _Plan:
        return _Plan(plan_id)

    cached = cache(ttl=60)(get_plan)
    await cached(1)

    plan = await cached(1)

    assert plan == _Plan(1)


def test_a_lock_across_processes_over_a_memory_backend_warns(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    with pytest.warns(OneProcessWarning, match="share_loads already shares it"):
        cache(ttl=60, stampede=Stampede(lock_ttl=5))


def test_locks_over_a_memory_backend_warn(new_async_locks: NewAsyncLocks) -> None:
    with pytest.warns(OneProcessWarning, match="a lock one worker holds doesn't hold off another"):
        new_async_locks()


def test_a_rate_limiter_over_a_memory_backend_warns(new_async_limiter: NewAsyncLimiter) -> None:
    with pytest.warns(OneProcessWarning, match="each worker lets the whole limit through"):
        new_async_limiter()


async def test_locks_and_a_rate_limiter_over_a_shared_backend_are_taken_as_they_are(tmp_path: Path) -> None:
    backend = AsyncSQLiteBackend(tmp_path / "cache.db")

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        AsyncLocks(backend)
        AsyncRateLimiter(backend)

    await backend.close()


async def test_a_lock_across_processes_over_sqlite_in_memory_warns() -> None:
    cache = AsyncCache(AsyncSQLiteBackend(":memory:"))

    with pytest.warns(OneProcessWarning, match="the backend lives in this process"):
        cache(ttl=60, stampede=Stampede(lock_ttl=5))

    await cache.close()


async def test_a_lock_across_processes_over_a_shared_backend_is_taken_as_it_is(tmp_path: Path) -> None:
    cache = AsyncCache(AsyncSQLiteBackend(tmp_path / "cache.db"))

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cache(ttl=60, stampede=Stampede(lock_ttl=5))

    await cache.close()


def test_a_fallback_over_the_backend_of_the_cache_is_refused() -> None:
    backend = AsyncMemoryBackend()

    with pytest.raises(InvalidOptionsError, match="it fails with it"):
        AsyncCache(backend, fallback=Fallback(backend))


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(lambda new_async_cache: new_async_cache()(ttl=-1), "ttl is -1", id="negative-ttl"),
        pytest.param(
            lambda new_async_cache: new_async_cache()(ttl=0),
            "no result would ever be stored",
            id="zero-ttl-stores-nothing",
        ),
        pytest.param(lambda _: IfSlow(600, after=0), r"IfSlow\.after is 0", id="if-slow-after-zero"),
        pytest.param(lambda _: IfSlow(0, after=1), r"IfSlow\.stale_for is 0", id="if-slow-stale-for-zero"),
        pytest.param(lambda _: IfError(-1), r"IfError\.stale_for is -1", id="if-error-stale-for-negative"),
        pytest.param(lambda _: Stale(if_error=0), r"IfError\.stale_for is 0", id="stale-if-error-zero"),
        pytest.param(
            lambda _: Stale(while_revalidate=-1),
            r"Stale\.while_revalidate is -1",
            id="stale-while-revalidate-negative",
        ),
        pytest.param(
            lambda _: Stampede(refresh_early=-1),
            r"Stampede\.refresh_early is -1",
            id="refresh-early-negative",
        ),
        pytest.param(lambda _: XFetch(beta=0), r"XFetch\.beta is 0", id="xfetch-beta-zero"),
        pytest.param(
            lambda new_async_cache: new_async_cache()(ttl=10, stampede=Stampede(refresh_early=10)),
            "must be shorter",
            id="refresh-early-as-long-as-the-ttl",
        ),
        pytest.param(
            lambda new_async_cache: new_async_cache()(ttl=60, stampede=Stampede(refresh_early=40, jitter=0.5)),
            "jitter counted",
            id="refresh-early-past-the-ttl-with-jitter",
        ),
        pytest.param(
            lambda new_async_cache: new_async_cache()(ttl=float("nan")),
            "ttl is nan",
            id="ttl-not-a-number",
        ),
        pytest.param(
            lambda _: Stale(while_revalidate=float("inf")),
            r"Stale\.while_revalidate is inf",
            id="stale-while-revalidate-infinite",
        ),
        pytest.param(lambda _: XFetch(beta=float("nan")), r"XFetch\.beta is nan", id="xfetch-beta-not-a-number"),
        pytest.param(lambda _: Stampede(jitter=1.5), r"Stampede\.jitter is 1\.5", id="jitter-over-one"),
        pytest.param(lambda _: Load(max_at_once=-1), r"Load\.max_at_once is -1", id="max-at-once-negative"),
        pytest.param(lambda _: Load(timeout=-1), r"Load\.timeout is -1", id="load-timeout-negative"),
        pytest.param(lambda _: NotFound(30), r"NotFound\.on is empty", id="not-found-on-no-error"),
        pytest.param(lambda _: NotFound(on=(ValueError,)), r"NotFound\.ttl is 0", id="not-found-ttl-zero"),
        pytest.param(lambda _: Store(slower_than=-1), r"Store\.slower_than is -1", id="store-slower-than-negative"),
        pytest.param(lambda _: Store(max_bytes=0), r"Store\.max_bytes is 0", id="store-max-bytes-zero"),
        pytest.param(
            lambda _: Fallback(AsyncMemoryBackend(), ttl=0),
            r"Fallback\.ttl is 0",
            id="fallback-ttl-zero",
        ),
        pytest.param(lambda _: Stale(refresh_timeout=0), r"Stale\.refresh_timeout is 0", id="refresh-timeout-zero"),
        pytest.param(lambda _: Backoff(first=0), r"Backoff\.first is 0", id="backoff-first-zero"),
        pytest.param(
            lambda _: Backoff(first=10, longest=5),
            r"Backoff\.longest is 5 and Backoff\.first is 10",
            id="backoff-longest-under-first",
        ),
        pytest.param(
            lambda _: AsyncSQLiteBackend(":memory:", timeout=-1),
            "timeout is -1",
            id="sqlite-timeout-negative",
        ),
    ],
)
def test_options_that_cannot_work_together_are_refused(
    new_async_cache: NewAsyncCache,
    make: Callable[[NewAsyncCache], object],
    message: str,
) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        make(new_async_cache)


def test_a_duration_as_if_error_answers_every_error_for_that_long() -> None:
    stale = Stale(if_error=timedelta(minutes=10))

    assert stale.if_error == IfError(600)


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda new_async_cache: new_async_cache()(ttl=True), id="ttl"),
        pytest.param(lambda _: Load(max_at_once=True), id="max-at-once"),
        pytest.param(lambda _: Stampede(jitter=True), id="jitter"),
    ],
)
def test_a_bool_is_no_number_of_an_option(
    new_async_cache: NewAsyncCache,
    make: Callable[[NewAsyncCache], object],
) -> None:
    with pytest.raises(TypeError, match="not bool"):
        make(new_async_cache)


def test_a_function_without_a_name_is_refused(new_async_cache: NewAsyncCache) -> None:
    async def add(first: int, second: int) -> int:
        return first + second

    with pytest.raises(TypeError, match="no name"):
        new_async_cache()(ttl=60)(functools.partial(add, 1))


async def test_a_function_takes_the_options_of_the_cache_it_leaves_out(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    source = Source()
    cache = new_async_cache(ttl=60, stale=Stale(while_revalidate=30), clock=clock)

    @cache()
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 2

    clock.now += 70
    stale = await get_user(1)

    assert stale["version"] == 1


async def test_an_option_of_the_function_wins_over_that_of_the_cache(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    source = Source()
    cache = new_async_cache(ttl=600, clock=clock)

    @cache(ttl=10)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    clock.now += 11
    await get_user(1)

    assert source.calls == 2


def test_a_function_with_no_ttl_of_its_own_or_of_the_cache_is_refused(new_async_cache: NewAsyncCache) -> None:
    with pytest.raises(InvalidOptionsError, match="ttl is given neither"):
        new_async_cache()()


@dataclass
class _Before:
    name: str


@dataclass
class _After:
    name: str
    # old entries decode as this type too: only the shape makes them misses
    email: str = ""


@dataclass
class _Plan:
    id: int


class _Deploy:
    """A deploy."""

    type Result = list[int]


class _NextDeploy:
    """The next deploy: Result is of the same name, for another type."""

    type Result = dict[str, int]


class _TickingClock:
    """Wall-clock seconds that go on by a second each time they are read."""

    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        self.now += 1
        return self.now
