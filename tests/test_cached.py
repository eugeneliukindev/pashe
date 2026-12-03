"""Cached functions on both sides: when a stored result answers and when the function runs."""

from __future__ import annotations

import asyncio
import enum
import functools
import logging
import math
import threading
import time
import warnings
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast, override

import pytest

import pashe
from pashe import AsyncCache, AsyncCachedBatchFunction, AsyncRateLimiter, Cache, Locks, RateLimiter
from pashe._internal.chance import RANDOM
from pashe.backends import AsyncMemoryBackend, MemoryBackend, SQLiteBackend
from pashe.compressors import Compressor, GzipCompressor
from pashe.contrib.msgspec import MsgspecJSONCodec
from pashe.errors import (
    BackendError,
    EntryError,
    EntryTooLargeError,
    InvalidOptionsError,
    LoadTimeoutError,
    NotFoundError,
    OneProcessWarning,
)
from pashe.hooks import CacheStatus, LoggingHook, Operation
from pashe.limits import SlidingWindow
from pashe.options import (
    Backoff,
    Fallback,
    IfError,
    IfSlow,
    Invalidation,
    Load,
    NotFound,
    Stale,
    Stampede,
    Store,
    XFetch,
)
from tests.harness.helpers import (
    LOOP_BLOCK_SECONDS,
    SYNC,
    FailingMemoryBackend,
    RecordingHook,
    Source,
    batch_function,
    cached_function,
    call,
    close,
    json_codecs,
    keys_apart,
    settled,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from pashe import AsyncCachedFunction, CachedFunction
    from pashe.codecs import Codec
    from pashe.hooks import CallEvent, ErrorEvent
    from tests.harness.helpers import Clock, EitherCache, NewCache, Side


class Color(enum.Enum):
    RED = 1


class UserNotFoundError(LookupError):
    pass


@dataclass
class User:
    id: int
    name: str


def results(events: list[CallEvent]) -> list[CacheStatus]:
    return [event.status for event in events]


# Hits and the TTL


async def test_a_second_call_is_answered_from_the_cache(new_process_cache: NewCache) -> None:
    events: list[CallEvent] = []
    cache = new_process_cache(hooks=[RecordingHook(events=events)])
    source = Source()
    get_user = cached_function(cache, source, ttl=60, key="user:{user_id}")

    first = await call(get_user, 42)
    second = await call(get_user, 42)

    assert first == second == {"id": 42, "version": 1}
    assert source.calls == 1
    assert results(events) == [CacheStatus.MISS, CacheStatus.HIT]
    assert events[0].key == "user:42"


async def test_other_arguments_load_results_of_their_own(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60)

    users = [await call(get_user, 1), await call(get_user, 2)]

    assert users == [{"id": 1, "version": 1}, {"id": 2, "version": 1}]
    assert source.calls == 2


@pytest.mark.parametrize("ttl", [90, 90.0, timedelta(seconds=90)])
@pytest.mark.parametrize(("elapsed", "loads"), [(89, 1), (91, 2)])
async def test_a_result_answers_until_its_ttl_ends(
    new_process_cache: NewCache,
    clock: Clock,
    ttl: object,
    elapsed: float,
    loads: int,
) -> None:
    cache = new_process_cache(clock=clock)
    source = Source()
    get_user = cached_function(cache, source, ttl=ttl)
    await call(get_user, 1)

    clock.now += elapsed
    await call(get_user, 1)

    assert source.calls == loads


@pytest.mark.parametrize("elapsed", range(55, 62))
async def test_the_seconds_left_agree_with_the_status_as_the_ttl_ends(side: Side, elapsed: float) -> None:
    events: list[CallEvent] = []
    ticking = _TickingClock()
    cache = side.new_cache(clock=ticking, hooks=[RecordingHook(events=events)])
    stale = Stale(while_revalidate=600)
    get_user = cached_function(cache, Source(), ttl=60, key="user:{user_id}", stale=stale)
    await call(get_user, 1)

    ticking.now += elapsed
    await call(get_user, 1)
    await close(cache)

    left = events[1].fresh_seconds_left
    assert left is not None
    assert (left > 0) is (events[1].status is CacheStatus.HIT)
    assert events[0].fresh_seconds_left == pytest.approx(60, abs=10)


@pytest.mark.parametrize(("elapsed", "loads"), [(4, 1), (6, 2)])
async def test_a_ttl_from_the_result(
    new_process_cache: NewCache,
    clock: Clock,
    elapsed: float,
    loads: int,
) -> None:
    cache = new_process_cache(clock=clock)
    source = Source()
    get_user = cached_function(cache, source, ttl=lambda user: timedelta(seconds=5 * user["version"]))
    await call(get_user, 1)

    clock.now += elapsed
    await call(get_user, 1)

    assert source.calls == loads


async def test_a_negative_ttl_from_the_result_is_not_stored_and_reported(new_process_cache: NewCache) -> None:
    errors: list[ErrorEvent] = []
    cache = new_process_cache(hooks=[RecordingHook(errors=errors)])
    source = Source()
    get_user = cached_function(cache, source, ttl=lambda _user: -1)

    await call(get_user, 1)
    await call(get_user, 1)

    assert source.calls == 2
    assert [type(event.error) for event in errors] == [InvalidOptionsError, InvalidOptionsError]


async def test_a_result_too_large_for_the_backend_answers_and_is_reported(side: Side) -> None:
    errors: list[ErrorEvent] = []
    cache = side.new_cache(side.memory(max_bytes=110), hooks=[RecordingHook(errors=errors)])
    get_user = cached_function(cache, Source(), ttl=60)

    assert await call(get_user, 1) == {"id": 1, "version": 1}

    assert [(event.operation, type(event.error)) for event in errors] == [(Operation.SET, EntryTooLargeError)]


async def test_a_call_answers_when_the_version_of_its_tag_is_too_large_for_the_backend(side: Side) -> None:
    errors: list[ErrorEvent] = []
    cache = side.new_cache(side.memory(max_bytes=500), hooks=[RecordingHook(errors=errors)])
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["a" * 500])

    assert await call(get_user, 1) == {"id": 1, "version": 1}
    assert await call(get_user.refresh, 1) == {"id": 1, "version": 1}

    assert source.calls == 2
    assert {(event.operation, type(event.error)) for event in errors} == {(Operation.GET, EntryTooLargeError)}


async def test_a_batch_answers_when_the_version_of_its_tag_is_too_large_for_the_backend(side: Side) -> None:
    errors: list[ErrorEvent] = []
    cache = side.new_cache(side.memory(max_bytes=500), hooks=[RecordingHook(errors=errors)])
    asked: list[list[int]] = []
    get_items = batch_function(cache, asked, tags=("a" * 500,))

    first = await call(get_items, [1, 2])
    again = await call(get_items, [1, 2])

    assert first == again
    assert asked == [[1, 2], [1, 2]]
    assert {(event.operation, type(event.error)) for event in errors} == {(Operation.GET_MANY, EntryTooLargeError)}


# set, refresh and delete


async def test_set_stores_a_result_without_loading(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60)

    await call(get_user.set, {"id": 1, "version": 7}, 1)

    assert await call(get_user, 1) == {"id": 1, "version": 7}
    assert source.calls == 0


async def test_refresh_loads_and_stores_whatever_is_stored(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60)
    await call(get_user, 1)
    source.version = 3

    refreshed = await call(get_user.refresh, 1)

    assert refreshed == {"id": 1, "version": 3}
    assert await call(get_user, 1) == {"id": 1, "version": 3}
    assert source.calls == 2


async def test_a_refresh_after_a_change_by_hand_stores_what_it_loaded(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60)
    await call(get_user, 1)
    await call(get_user.delete, 2)
    source.version = 3

    await call(get_user.refresh, 1)

    assert await call(get_user, 1) == {"id": 1, "version": 3}
    assert source.calls == 2


async def test_a_refresh_the_policy_does_not_store_drops_the_old_result(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, store=Store(when=lambda user: user["version"] == 1))
    await call(get_user, 1)
    source.version = 2

    await call(get_user.refresh, 1)

    assert await call(get_user, 1) == {"id": 1, "version": 2}
    assert source.calls == 3


async def test_delete_drops_the_result(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60)
    await call(get_user, 1)

    removed = await call(get_user.delete, 1)

    assert removed
    await call(get_user, 1)
    assert source.calls == 2


async def test_delete_of_a_missing_result_answers_false(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    get_user = cached_function(cache, Source(), ttl=60)

    removed = await call(get_user.delete, 1)

    assert not removed


async def test_invalidate_all_of_a_function_makes_every_result_load_again(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60)
    await call(get_user, 1)
    await call(get_user, 2)

    await call(get_user.invalidate_all)
    await call(get_user, 1)
    await call(get_user, 2)

    assert source.calls == 4


async def test_invalidate_all_spares_a_function_of_the_same_name_with_another_key(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    users, admins = Source(), Source()
    # one factory makes both: one __qualname__, two key templates
    get_user = cached_function(cache, users, ttl=60, key="user:{user_id}")
    get_admin = cached_function(cache, admins, ttl=60, key="admin:{user_id}")
    await call(get_user, 1)
    await call(get_admin, 1)

    await call(get_user.invalidate_all)
    await call(get_user, 1)
    await call(get_admin, 1)

    assert (users.calls, admins.calls) == (2, 1)


async def test_invalidate_all_of_a_cache_makes_every_result_load_again(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    await call(get_user, 1)

    await call(cache.invalidate_all)
    await call(get_user, 1)
    await call(get_user, 1)

    assert source.calls == 2


async def test_delete_all_removes_the_entries_and_keeps_the_keys_of_the_cache(side: Side) -> None:
    backend = side.memory()
    cache = side.new_cache(backend, prefix="shop:")
    source = Source()
    get_user = cached_function(cache, source, ttl=60, key="user:{user_id}")
    await call(get_user, 1)
    await call(get_user, 2)

    removed = await call(cache.delete_all)

    assert removed == 2
    assert await call(backend.get, "shop:user:1") is None
    assert await call(backend.get, "shop:__tag:__all") is not None


async def test_delete_all_starting_with_removes_those_entries_alone(side: Side) -> None:
    cache = side.new_cache(side.memory())
    users, orders = Source(), Source()
    get_user = cached_function(cache, users, ttl=60, key="user:{user_id}")
    get_order = cached_function(cache, orders, ttl=60, key="order:{user_id}")
    await call(get_user, 1)
    await call(get_order, 1)

    removed = await call(cache.delete_all, starting_with="user:")
    await call(get_user, 1)
    await call(get_order, 1)

    assert removed == 1
    assert (users.calls, orders.calls) == (2, 1)


async def test_delete_all_over_a_near_cache_drops_its_copies(side: Side) -> None:
    cache, source = side.new_cache(side.near()), Source()
    get_user = cached_function(cache, source, ttl=60, key="user:{user_id}")
    await call(get_user, 1)

    deleted = await call(cache.delete_all)
    await call(get_user, 1)

    assert (deleted, source.calls) == (1, 2)


async def test_delete_all_refuses_the_keys_of_the_cache_own(side: Side) -> None:
    cache = side.new_cache(side.memory())

    with pytest.raises(InvalidOptionsError, match="the keys of the cache's own"):
        await call(cache.delete_all, starting_with="__lock:")


def test_a_tag_that_starts_as_a_tag_of_pashe_is_refused(side: Side) -> None:
    cache = side.new_cache(side.memory())

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        cache(ttl=60, tags=["__all"])


# Tags


async def test_invalidating_a_tag_makes_its_results_load_again(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    await call(get_user, 1)

    await call(cache.invalidate_tags, "users")
    await call(get_user, 1)

    assert source.calls == 2


async def test_invalidating_a_tag_leaves_the_results_of_other_tags(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    users, orders = Source(), Source()
    get_user = cached_function(cache, users, ttl=60, key="user:{user_id}", tags=["users"])
    get_order = cached_function(cache, orders, ttl=60, key="order:{user_id}", tags=["orders"])
    await call(get_user, 1)
    await call(get_order, 1)

    await call(cache.invalidate_tags, "users")
    await call(get_user, 1)
    await call(get_order, 1)

    assert (users.calls, orders.calls) == (2, 1)


async def test_a_tag_of_yours_keeps_its_version_for_a_month_after_it_was_read(side: Side, clock: Clock) -> None:
    backend = side.memory(clock=clock)
    cache = side.new_cache(backend, clock=clock)
    get_user = cached_function(cache, Source(), ttl=60, tags=["user:{user_id}"])
    await call(get_user, 1)
    at_first = await call(backend.ttl, "__tag:user:1")

    clock.now += 86_400 * 20
    RANDOM.seed(0)
    for _ in range(20_000):
        await call(get_user, 1)
    renewed = await call(backend.ttl, "__tag:user:1")
    clock.now += 86_400 * 31

    assert at_first == renewed == 86_400 * 30
    assert await call(backend.get, "__tag:user:1") is None


async def test_the_versions_of_pashe_have_no_end(side: Side) -> None:
    backend = side.memory()
    get_user = cached_function(side.new_cache(backend), Source(), ttl=60, tags=["users"])
    await call(get_user, 1)

    versions = [key for key in backend._entries if key.startswith("__tag:__")]  # noqa: SLF001 - no call lists the keys
    ends = [await call(backend.ttl, version) for version in versions]

    assert ends == [math.inf, math.inf]


async def test_a_soft_invalidation_answers_stale_while_it_refreshes(new_process_cache: NewCache, clock: Clock) -> None:
    events: list[CallEvent] = []
    cache, source = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)]), Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"], stale=Stale(while_revalidate=600))
    await call(get_user, 1)
    source.version = 2

    await call(functools.partial(cache.invalidate_tags, mode=Invalidation.SOFT), "users")
    stale = await call(get_user, 1)
    await settled(cache)
    fresh = await call(get_user, 1)

    assert stale == {"id": 1, "version": 1}
    assert fresh == {"id": 1, "version": 2}
    assert results(events) == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE, CacheStatus.HIT]


async def test_a_soft_invalidation_of_a_result_with_no_stale_window_is_a_miss(new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    await call(get_user, 1)

    await call(functools.partial(cache.invalidate_tags, mode=Invalidation.SOFT), "users")
    await call(get_user, 1)

    assert source.calls == 2


async def test_a_soft_invalidation_starts_the_stale_window_at_its_moment(
    new_process_cache: NewCache, clock: Clock
) -> None:
    cache, source = new_process_cache(clock=clock), Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"], stale=Stale(while_revalidate=10))
    await call(get_user, 1)
    await call(functools.partial(cache.invalidate_tags, mode=Invalidation.SOFT), "users")
    clock.now += 11

    await call(get_user, 1)

    assert source.calls == 2


async def test_a_hard_invalidation_after_a_soft_one_is_a_miss(new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"], stale=Stale(while_revalidate=600))
    await call(get_user, 1)
    source.version = 2

    await call(functools.partial(cache.invalidate_tags, mode=Invalidation.SOFT), "users")
    await call(cache.invalidate_tags, "users")
    answer = await call(get_user, 1)

    assert answer == {"id": 1, "version": 2}


async def test_a_soft_invalidate_all_leaves_every_result_stale(new_process_cache: NewCache) -> None:
    events: list[CallEvent] = []
    cache, source = new_process_cache(hooks=[RecordingHook(events=events)]), Source()
    get_user = cached_function(cache, source, ttl=60, stale=Stale(while_revalidate=600))
    await call(get_user, 1)

    await call(cache.invalidate_all, mode=Invalidation.SOFT)
    await call(get_user, 1)
    await settled(cache)

    assert results(events) == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE]


async def test_a_soft_invalidate_all_of_a_function_leaves_its_results_stale(new_process_cache: NewCache) -> None:
    events: list[CallEvent] = []
    cache, source = new_process_cache(hooks=[RecordingHook(events=events)]), Source()
    get_user = cached_function(cache, source, ttl=60, stale=Stale(while_revalidate=600))
    await call(get_user, 1)

    await call(functools.partial(get_user.invalidate_all, mode=Invalidation.SOFT))
    await call(get_user, 1)
    await settled(cache)

    assert results(events) == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE]


def test_a_soft_invalidation_that_loses_every_compare_and_set_is_a_hard_one() -> None:
    class Contended(MemoryBackend):
        @override
        def set_if_equals(
            self,
            key: str,
            value: bytes,
            new_value: bytes,
            /,
            *,
            ttl: float | None = None,
        ) -> bool:
            return False

    with warnings.catch_warnings(action="ignore", category=OneProcessWarning):
        cache = Cache(Contended())
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"], stale=Stale(while_revalidate=600))
    get_user(1)

    cache.invalidate_tags("users", mode=Invalidation.SOFT)
    get_user(1)

    assert source.calls == 2


async def test_an_invalidation_mode_of_another_type_is_refused(side: Side) -> None:
    cache = side.new_cache()

    with pytest.raises(TypeError, match="mode"):
        await call(
            functools.partial(cache.invalidate_tags, mode=cast("Invalidation", "soft")), "users"
        )  # the type it refuses


async def test_each_invalidation_gives_a_tag_another_version(side: Side) -> None:
    backend = side.memory()
    cache = side.new_cache(backend)

    versions = []
    for _ in range(3):
        await call(cache.invalidate_tags, "users")
        versions.append(await call(backend.get, "__tag:users"))

    assert len(set(versions)) == 3
    assert {len(version) for version in versions if version is not None} == {16}


async def test_what_is_no_version_under_the_key_of_a_tag_is_an_error(side: Side) -> None:
    backend = side.memory()
    get_user = cached_function(side.new_cache(backend), Source(), ttl=60, tags=["users"])
    await call(backend.set, "__tag:users", b"4 2")

    with pytest.raises(EntryError, match="not letters and digits"):
        await call(get_user, 1)


async def test_a_result_whose_version_ended_is_a_miss(side: Side) -> None:
    backend = side.memory()
    source = Source()
    get_user = cached_function(side.new_cache(backend), source, ttl=60, tags=["users"])
    await call(get_user, 1)

    await call(backend.delete, "__tag:users")
    await call(get_user, 1)

    assert source.calls == 2


async def test_a_tag_template_names_a_tag_per_call(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["user:{user_id}"])
    await call(get_user, 1)
    await call(get_user, 2)

    await call(cache.invalidate_tags, "user:1")
    await call(get_user, 1)
    await call(get_user, 2)

    assert source.calls == 3


async def test_every_invalidation_of_a_tag_takes_effect(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    await call(get_user, 1)
    await call(cache.invalidate_tags, "users")
    await call(get_user, 1)

    await call(cache.invalidate_tags, "users")
    await call(get_user, 1)

    assert source.calls == 3


async def test_a_tag_invalidated_before_any_result_still_caches(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    await call(cache.invalidate_tags, "users")

    await call(get_user, 1)
    await call(get_user, 1)

    assert source.calls == 1


async def test_an_invalidation_reaches_every_process(side: Side) -> None:
    backend = side.memory()
    reader, writer = side.new_cache(backend), side.new_cache(backend)
    source = Source()
    get_user = cached_function(reader, source, ttl=60, tags=["users"])
    await call(get_user, 1)

    await call(writer.invalidate_tags, "users")
    await call(get_user, 1)

    assert source.calls == 2


async def test_invalidates_drops_the_results_of_its_tags_after_a_write(side: Side, new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60, tags=["user:{user_id}"])
    await call(get_user, 1)
    await call(get_user, 2)

    await call(_rename(cache, side), 1)
    await call(get_user, 1)
    await call(get_user, 2)

    assert source.calls == 3


async def test_invalidates_drops_them_after_a_write_that_raised_too(side: Side, new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60, tags=["user:{user_id}"])
    await call(get_user, 1)

    with pytest.raises(ValueError, match="half written"):
        await call(_rename(cache, side, ValueError("half written")), 1)
    await call(get_user, 1)

    assert source.calls == 2


async def test_invalidates_hands_a_failing_backend_to_the_hooks_and_returns(side: Side) -> None:
    errors: list[ErrorEvent] = []
    backend = side.failing_memory()
    rename = _rename(side.new_cache(backend, hooks=[RecordingHook(errors=errors)]), side)
    backend.down = True

    await call(rename, 1)

    assert [(event.operation, event.key) for event in errors] == [(Operation.INVALIDATE, "user:1")]


def test_invalidates_refuses_a_template_of_no_parameter() -> None:
    cache = Cache(MemoryBackend())

    with pytest.raises(InvalidOptionsError, match=r"names \{team_id\}"):
        cache.invalidates(tags=["team:{team_id}"])(lambda user_id: user_id)


# By hand


async def test_get_of_a_cached_function_reads_without_loading(new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60, key="user:{user_id}")
    missing = await call(get_user.get, 1)
    await call(get_user, 1)

    cached = await call(get_user.get, 1)

    assert missing is None
    assert cached == {"id": 1, "version": 1}
    assert source.calls == 1


# Errors of the function


async def test_negative_caching_keeps_a_not_found(new_process_cache: NewCache) -> None:
    events: list[CallEvent] = []
    cache = new_process_cache(hooks=[RecordingHook(events=events)])
    source = Source()
    source.error = UserNotFoundError()
    get_user = cached_function(cache, source, ttl=60, not_found=NotFound(30, on=(UserNotFoundError,)))

    with pytest.raises(NotFoundError) as loaded:
        await call(get_user, 1)
    with pytest.raises(NotFoundError) as cached:
        await call(get_user, 1)

    assert isinstance(loaded.value.__cause__, UserNotFoundError)
    assert cached.value.__cause__ is None
    assert source.calls == 1
    assert results(events) == [CacheStatus.MISS, CacheStatus.NOT_FOUND]


async def test_a_not_found_is_asked_again_after_its_ttl(new_process_cache: NewCache, clock: Clock) -> None:
    cache = new_process_cache(clock=clock)
    source = Source()
    source.error = UserNotFoundError()
    get_user = cached_function(cache, source, ttl=60, not_found=NotFound(30, on=(UserNotFoundError,)))
    with pytest.raises(NotFoundError):
        await call(get_user, 1)
    source.error = None

    clock.now += 31
    user = await call(get_user, 1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 2


async def test_errors_of_the_function_are_not_cached(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    source.error = RuntimeError("source is down")
    get_user = cached_function(cache, source, ttl=60)

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await call(get_user, 1)

    assert source.calls == 2


# Stale results


async def test_stale_while_revalidate_answers_at_once_and_refreshes(new_process_cache: NewCache, clock: Clock) -> None:
    events: list[CallEvent] = []
    cache = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)])
    source = Source()
    options: dict[str, object] = {"ttl": 60, "stale": Stale(while_revalidate=600)}
    get_user = cached_function(cache, source, **options)
    await call(get_user, 1)
    clock.now += 61
    source.version = 2

    stale = await call(get_user, 1)
    await close(cache)
    # a closed backend takes no calls
    later = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)])
    fresh = await call(cached_function(later, source, **options), 1)

    assert stale == {"id": 1, "version": 1}
    assert fresh == {"id": 1, "version": 2}
    assert results(events) == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE, CacheStatus.HIT]


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_refresh_in_the_background_slower_than_its_window_still_stores(
    new_process_cache: NewCache, clock: Clock
) -> None:
    version = 1

    async def load_version() -> int:
        if version > 1:
            await asyncio.sleep(0.2)
        return version

    cache = new_process_cache(clock=clock)

    assert isinstance(cache, AsyncCache)
    get_version = cache(ttl=60, stale=Stale(while_revalidate=0.05))(load_version)
    await get_version()
    clock.now += 60.01
    version = 2

    stale = await get_version()
    await cache.close()
    # a closed backend takes no calls
    later = new_process_cache(clock=clock)
    assert isinstance(later, AsyncCache)
    fresh = await later(ttl=60, stale=Stale(while_revalidate=0.05))(load_version)()

    assert (stale, fresh) == (1, 2)


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
# a thread cannot be cancelled: the sync side runs it out
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_refresh_in_the_background_longer_than_refresh_for_is_cancelled_and_reported(
    new_process_cache: NewCache, clock: Clock
) -> None:
    errors: list[ErrorEvent] = []
    version = 1

    async def load_version() -> int:
        if version > 1:
            await asyncio.sleep(1)
        return version

    cache = new_process_cache(clock=clock, hooks=[RecordingHook(errors=errors)])
    assert isinstance(cache, AsyncCache)
    get_version = cache(ttl=60, stale=Stale(while_revalidate=30, refresh_timeout=0.05))(load_version)
    await get_version()
    clock.now += 60.01
    version = 2

    assert await get_version() == 1
    await cache.close()

    assert [(event.operation, type(event.error)) for event in errors] == [(Operation.REFRESH, TimeoutError)]


async def test_stale_if_error_answers_a_failing_function(new_process_cache: NewCache, clock: Clock) -> None:
    errors: list[ErrorEvent] = []
    events: list[CallEvent] = []
    cache = new_process_cache(clock=clock, hooks=[RecordingHook(events=events, errors=errors)])
    source = Source()
    get_user = cached_function(cache, source, ttl=60, stale=Stale(if_error=IfError(600, on=(RuntimeError,))))
    await call(get_user, 1)
    clock.now += 61
    source.error = RuntimeError("down")

    user = await call(get_user, 1)

    assert user == {"id": 1, "version": 1}
    assert results(events)[-1] is CacheStatus.STALE_IF_ERROR
    assert isinstance(errors[-1].error, RuntimeError)


@pytest.mark.parametrize("batch", [False, True], ids=["function", "batch"])
async def test_a_stale_result_whose_window_ends_while_the_load_fails_still_answers(
    side: Side,
    clock: Clock,
    *,
    batch: bool,
) -> None:
    cache = side.new_cache(clock=clock)
    fails = False

    def load_one(item: int) -> int:
        if fails:
            clock.now += 600
            msg = "down"
            raise RuntimeError(msg)
        return item

    def load_many(items: list[int]) -> dict[int, int]:
        return {item: load_one(item) for item in items}

    decorator: Any = cache.batch if batch else cache
    function: Any = load_many if batch else load_one
    get_items = decorator(ttl=60, stale=Stale(if_error=600))(side.function(function))
    asked: Any = [1] if batch else 1
    expected: Any = {1: 1} if batch else 1
    await call(get_items, asked)
    clock.now += 61
    fails = True

    answered = await call(get_items, asked)

    assert answered == expected


async def test_stale_if_error_lets_other_errors_through(new_process_cache: NewCache, clock: Clock) -> None:
    cache = new_process_cache(clock=clock)
    source = Source()
    get_user = cached_function(cache, source, ttl=60, stale=Stale(if_error=IfError(600, on=(RuntimeError,))))
    await call(get_user, 1)
    clock.now += 61
    source.error = ValueError("not a event it answers")

    with pytest.raises(ValueError, match="not a event"):
        await call(get_user, 1)


def test_one_error_stands_for_a_tuple_of_it() -> None:
    assert IfError(60, on=KeyError) == IfError(60, on=(KeyError,))
    assert NotFound(60, on=KeyError) == NotFound(60, on=(KeyError,))


async def test_stale_if_error_takes_a_timedelta(clock: Clock) -> None:
    cache = AsyncCache(AsyncMemoryBackend(), clock=clock)
    source = Source()
    stale = Stale(if_error=timedelta(minutes=1))
    get_user = cached_function(cache, source, ttl=timedelta(seconds=10), stale=stale)
    await get_user(1)
    clock.now += 30
    source.error = RuntimeError("the source is down")

    user = await get_user(1)

    assert user == {"id": 1, "version": 1}


async def test_stale_if_slow_answers_while_the_load_goes_on(side: Side, clock: Clock) -> None:
    events: list[CallEvent] = []
    slow = False
    get_user: CachedFunction[[int], int] | AsyncCachedFunction[[int], int]
    cache: EitherCache
    if side is SYNC:
        cache = sync_cache = Cache(MemoryBackend(), hooks=[RecordingHook(events=events)], clock=clock)

        @sync_cache(ttl=60, stale=Stale(if_slow=IfSlow(600, after=0.05)))
        def load_user(user_id: int) -> int:
            if slow:
                time.sleep(0.3)
            return user_id * 10 + int(slow)

        get_user = load_user
    else:
        cache = async_cache = AsyncCache(AsyncMemoryBackend(), hooks=[RecordingHook(events=events)], clock=clock)

        @async_cache(ttl=60, stale=Stale(if_slow=IfSlow(600, after=0.05)))
        async def aload_user(user_id: int) -> int:
            if slow:
                await asyncio.sleep(0.3)
            return user_id * 10 + int(slow)

        get_user = aload_user
    await call(get_user, 1)
    clock.now += 61
    slow = True

    stale = await call(get_user, 1)
    await settled(cache)
    fresh = await call(get_user, 1)

    assert (stale, fresh) == (10, 11)
    assert results(events)[1] is CacheStatus.STALE_IF_SLOW


# Stampedes


async def test_refresh_early_refreshes_a_fresh_result_in_its_last_seconds(
    new_process_cache: NewCache, clock: Clock
) -> None:
    events: list[CallEvent] = []
    cache = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)])
    source = Source()
    options: dict[str, object] = {"ttl": 60, "stampede": Stampede(refresh_early=10)}
    get_user = cached_function(cache, source, **options)
    await call(get_user, 1)
    source.version = 2

    clock.now += 40
    early = await call(get_user, 1)
    clock.now += 15
    due = await call(get_user, 1)
    await close(cache)
    # a closed backend takes no calls
    later = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)])
    refreshed = await call(cached_function(later, source, **options), 1)

    assert (early["version"], due["version"], refreshed["version"]) == (1, 1, 2)
    assert source.calls == 2
    assert results(events) == [CacheStatus.MISS, CacheStatus.HIT, CacheStatus.HIT, CacheStatus.HIT]


@pytest.mark.parametrize(("beta", "refreshes"), [(1e12, 1), (0, 0)], ids=["xfetch", "off"])
async def test_xfetch_refreshes_a_fresh_result_as_its_paper_says(side: Side, beta: float, refreshes: int) -> None:
    cache = side.new_cache(side.memory())
    source = Source()
    stampede = Stampede(refresh_early=XFetch(beta=beta) if beta else 0)
    get_user = cached_function(cache, source, ttl=60, stampede=stampede)
    # a load of a few microseconds: a beta this large refreshes at once
    await call(get_user, 1)

    user = await call(get_user, 1)
    await close(cache)

    assert user["version"] == 1
    assert source.calls == 1 + refreshes


# A hard limit of a load


async def test_a_load_past_its_timeout_is_cancelled() -> None:
    cache = AsyncCache(AsyncMemoryBackend())
    cancelled = asyncio.Event()

    @cache(ttl=60, load=Load(timeout=0.01))
    async def get_user(user_id: int) -> int:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return user_id

    with pytest.raises(LoadTimeoutError) as raised:
        await get_user(1)

    assert cancelled.is_set()
    assert raised.value.timeout_seconds == 0.01
    await cache.close()


async def test_a_load_past_its_timeout_answers_stale_if_error(clock: Clock) -> None:
    cache = AsyncCache(AsyncMemoryBackend(), clock=clock)
    slow = False

    @cache(ttl=60, stale=Stale(if_error=600), load=Load(timeout=0.01))
    async def get_user(user_id: int) -> int:
        if slow:
            await asyncio.sleep(10)
        return user_id

    await get_user(1)
    clock.now += 61
    slow = True

    assert await get_user(1) == 1
    await cache.close()


async def test_a_timeout_error_of_the_load_itself_passes_as_it_is() -> None:
    cache = AsyncCache(AsyncMemoryBackend())

    @cache(ttl=60, load=Load(timeout=10))
    async def get_user(user_id: int) -> int:
        raise TimeoutError(user_id)

    with pytest.raises(TimeoutError) as raised:
        await get_user(1)

    assert not isinstance(raised.value, LoadTimeoutError)
    await cache.close()


async def test_a_timeout_counts_the_wait_for_a_place_too() -> None:
    cache = AsyncCache(AsyncMemoryBackend())
    release = asyncio.Event()

    @cache(ttl=60, load=Load(max_at_once=1, timeout=0.05))
    async def get_user(user_id: int) -> int:
        await release.wait()
        return user_id

    holder = asyncio.create_task(get_user(1))
    await asyncio.sleep(0)
    with pytest.raises(LoadTimeoutError):
        await get_user(2)

    release.set()
    with pytest.raises(LoadTimeoutError):
        await holder
    await cache.close()


async def test_the_key_of_a_not_found_starts_with_the_prefix_of_the_cache(side: Side) -> None:
    cache = side.new_cache(side.memory(), prefix="shop:")
    source = Source()
    source.error = UserNotFoundError()
    get_user = cached_function(
        cache, source, ttl=60, key="user:{user_id}", not_found=NotFound(30, on=(UserNotFoundError,))
    )

    with pytest.raises(NotFoundError) as raised:
        await call(get_user, 1)

    assert raised.value.key == "shop:user:1"


def test_a_sync_cache_refuses_a_timeout_of_its_loads() -> None:
    with pytest.raises(InvalidOptionsError, match="cannot be stopped in its thread"):
        Cache(MemoryBackend())(ttl=60, load=Load(timeout=1))


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_share_loads_shares_one_load_between_tasks(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    started = 0
    release = asyncio.Event()

    @cache(ttl=60, stampede=Stampede(share_loads=True))
    async def get_user(user_id: int) -> int:
        nonlocal started
        started += 1
        await release.wait()
        return user_id

    calls = [asyncio.create_task(get_user(1)) for _ in range(5)]
    await asyncio.sleep(0.01)
    release.set()
    users = await asyncio.gather(*calls)

    assert users == [1] * 5
    assert started == 1


@pytest.mark.parametrize("side", ["sync"], indirect=True)
def test_share_loads_shares_one_load_between_threads(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, Cache)
    started = 0
    release = threading.Event()

    @cache(ttl=60, stampede=Stampede(share_loads=True))
    def get_user(user_id: int) -> int:
        nonlocal started
        started += 1
        release.wait(1)
        return user_id

    users: list[int] = []
    threads = [threading.Thread(target=lambda: users.append(get_user(1))) for _ in range(5)]

    for thread in threads:
        thread.start()
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join()

    assert users == [1] * 5
    assert started == 1


@pytest.mark.parametrize("side", ["sync"], indirect=True)
def test_threads_that_share_a_failing_load_each_get_its_error(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, Cache)
    started = 0
    release = threading.Event()

    @cache(ttl=60)
    def get_user(user_id: int) -> int:
        nonlocal started
        started += 1
        release.wait(1)
        msg = f"user {user_id} is gone"
        raise LookupError(msg)

    errors: list[BaseException] = []

    def fetch() -> None:
        try:
            get_user(1)
        except LookupError as error:
            errors.append(error)

    threads = [threading.Thread(target=fetch) for _ in range(5)]
    for thread in threads:
        thread.start()
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join()

    assert [str(error) for error in errors] == ["user 1 is gone"] * 5
    assert started == 1


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_waiter_loads_when_the_caller_it_waited_for_is_cancelled(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    loads = 0
    loading = asyncio.Event()

    @cache(ttl=60)
    async def get_user(user_id: int) -> int:  # noqa: ARG001 - the argument names the key
        nonlocal loads
        loads += 1
        loading.set()
        await asyncio.sleep(0.05)
        return loads

    first = asyncio.create_task(get_user(1))
    await loading.wait()
    waiter = asyncio.create_task(get_user(1))
    await asyncio.sleep(0)

    first.cancel()
    loaded = await waiter

    assert loaded == 2
    assert await get_user(1) == 2


async def test_lock_for_loads_once_for_all_processes() -> None:
    backend = AsyncMemoryBackend()
    loads = 0

    def cached(cache: AsyncCache) -> AsyncCachedFunction[[int], int]:
        @cache(ttl=60, key="user:{user_id}", stampede=Stampede(lock_ttl=5))
        async def get_user(user_id: int) -> int:
            nonlocal loads
            loads += 1
            await asyncio.sleep(0.05)
            return user_id

        return get_user

    first, second = cached(AsyncCache(backend)), cached(AsyncCache(backend))

    users = await asyncio.gather(first(1), second(1))

    assert list(users) == [1, 1]
    assert loads == 1


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_call_after_an_invalidation_shares_no_load_started_before_it(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    version = 1
    loading = asyncio.Event()

    @cache(ttl=60, tags=["users"])
    async def get_version() -> int:
        read = version
        loading.set()
        await asyncio.sleep(0.05)
        return read

    before = asyncio.create_task(get_version())
    await loading.wait()
    version = 2
    await cache.invalidate_tags("users")
    after = await get_version()

    assert (await before, after) == (1, 2)


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_load_that_started_before_invalidate_is_neither_shared_nor_stored(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    version = 1
    loading = asyncio.Event()

    @cache(ttl=60, key="user:{user_id}")
    async def get_version(user_id: int) -> int:  # noqa: ARG001 - the key names it
        read = version
        loading.set()
        await asyncio.sleep(0.05)
        return read

    before = asyncio.create_task(get_version(1))
    await loading.wait()
    version = 2
    await get_version.delete(1)
    after = await get_version(1)

    assert (await before, after, await get_version(1)) == (1, 2, 2)


@pytest.mark.parametrize(
    "stale",
    [Stale(if_error=60), Stale(if_slow=IfSlow(60, after=30))],
    ids=["if_error", "if_slow"],
)
def test_a_stale_result_answers_at_once_while_every_place_is_taken(clock: Clock, stale: Stale) -> None:
    cache = Cache(MemoryBackend(clock=clock), clock=clock)
    started, release = threading.Event(), threading.Event()
    loads: list[int] = []

    @cache(ttl=10, stale=stale, load=Load(max_at_once=1))
    def get_report(report_id: int) -> int:
        loads.append(report_id)
        if report_id == 2:
            started.set()
            release.wait(timeout=5)
        return report_id

    get_report(1)
    clock.now += 11
    holder = threading.Thread(target=get_report, args=(2,))
    holder.start()
    started.wait(timeout=5)

    answer = get_report(1)
    held = holder.is_alive()
    release.set()
    holder.join()
    cache.close()

    assert (answer, held, loads) == (1, True, [1, 2])


@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_max_at_once_limits_the_loads_at_once(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    running = peak = 0

    @cache(ttl=60, load=Load(max_at_once=1))
    async def get_user(user_id: int) -> int:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        return user_id

    users = await asyncio.gather(*(get_user(user_id) for user_id in range(4)))

    assert users == [0, 1, 2, 3]
    assert peak == 1


async def test_a_function_that_calls_itself_loads_within_its_one_slot(side: Side) -> None:
    load = Load(max_at_once=1)
    depth: CachedFunction[[int], int] | AsyncCachedFunction[[int], int]
    if side is SYNC:
        sync_cache = Cache(MemoryBackend())

        @sync_cache(ttl=60, load=load)
        def load_depth(node: int) -> int:
            return 0 if node == 0 else 1 + load_depth(node - 1)

        depth = load_depth
    else:
        async_cache = AsyncCache(AsyncMemoryBackend())

        @async_cache(ttl=60, load=load)
        async def aload_depth(node: int) -> int:
            return 0 if node == 0 else 1 + await aload_depth(node - 1)

        depth = aload_depth

    found = await asyncio.wait_for(call(depth, 3), timeout=1)

    assert found == 3


async def test_calls_of_a_function_from_tasks_of_its_load_wait_for_no_place() -> None:
    cache = AsyncCache(AsyncMemoryBackend())

    @cache(ttl=60, load=Load(max_at_once=1))
    async def count_nodes(depth: int) -> int:
        if depth == 0:
            return 1
        below = await asyncio.gather(count_nodes(depth - 1), count_nodes(0))
        return sum(below)

    nodes = await asyncio.wait_for(count_nodes(2), timeout=5)

    assert nodes == 3


@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_jitter_spreads_when_results_expire(new_process_cache: NewCache, clock: Clock) -> None:
    cache = new_process_cache(clock=clock)
    assert isinstance(cache, AsyncCache)
    source = Source()
    get_user = cached_function(cache, source, ttl=100, stampede=Stampede(jitter=0.5))
    for user_id in range(20):
        await get_user(user_id)

    clock.now += 100
    for user_id in range(20):
        await get_user(user_id)

    assert 20 < source.calls < 40


# A failing backend


async def test_the_logging_hook_logs_what_a_failing_backend_worked_around(
    side: Side, caplog: pytest.LogCaptureFixture
) -> None:
    backend = side.failing_memory()
    cache = side.new_cache(backend, hooks=[LoggingHook()])
    get_user = cached_function(cache, Source(), ttl=60, key="user:{user_id}")
    backend.down = True

    with caplog.at_level(logging.WARNING, logger="pashe"):
        await call(get_user, 1)

    (record,) = caplog.records
    assert record.message == "pashe: get 'user:1': the backend is down"
    assert (record.pashe_operation, record.pashe_key) == ("get", "user:1")  # type: ignore[attr-defined]  # extra
    assert record.exc_info is not None


async def test_a_failing_backend_loads_and_reports(side: Side) -> None:
    errors: list[ErrorEvent] = []
    backend = side.failing_memory()
    cache = side.new_cache(backend, hooks=[RecordingHook(errors=errors)])
    source = Source()
    get_user = cached_function(cache, source, ttl=60, key="user:{user_id}")
    backend.down = True

    users = [await call(get_user, 1), await call(get_user, 1)]

    assert users == [{"id": 1, "version": 1}] * 2
    assert source.calls == 2
    assert all(isinstance(event.error, BackendError) for event in errors)
    assert (errors[0].operation, errors[0].key) == (Operation.GET, "user:1")


async def test_the_fallback_answers_while_the_backend_fails(side: Side) -> None:
    events: list[CallEvent] = []
    backend = side.failing_memory()
    cache = side.new_cache(backend, hooks=[RecordingHook(events=events)], fallback=Fallback(side.memory()))
    source = Source()
    get_user = cached_function(cache, source, ttl=60)
    backend.down = True

    await call(get_user, 1)
    user = await call(get_user, 1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 1
    assert results(events) == [CacheStatus.MISS, CacheStatus.FALLBACK]


async def test_a_load_of_no_cache_over_a_failing_backend_answers_from_the_fallback_after_it(side: Side) -> None:
    events: list[CallEvent] = []
    backend = side.failing_memory()
    cache = side.new_cache(backend, hooks=[RecordingHook(events=events)], fallback=Fallback(side.memory()))
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    backend.down = True
    with pashe.no_cache():
        await call(get_user, 1)

    user = await call(get_user, 1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 1
    assert results(events) == [CacheStatus.MISS, CacheStatus.FALLBACK]


async def test_an_entry_of_the_fallback_past_its_windows_is_a_miss(side: Side, clock: Clock) -> None:
    backend = side.failing_memory()
    cache = side.new_cache(backend, fallback=Fallback(side.memory(), ttl=600), clock=clock)
    source = Source()
    get_user = cached_function(cache, source, ttl=0, stale=Stale(if_error=30))
    backend.down = True
    await call(get_user, 1)
    clock.now += 31

    await call(get_user, 1)

    assert source.calls == 2


@pytest.mark.parametrize(("elapsed", "loads"), [(9, 1), (11, 2)])
async def test_a_result_stays_in_the_fallback_for_its_ttl(
    side: Side,
    clock: Clock,
    elapsed: float,
    loads: int,
) -> None:
    backend = side.failing_memory()
    kept = side.memory(clock=clock)
    cache = side.new_cache(backend, clock=clock, fallback=Fallback(kept, ttl=10))
    source = Source()
    get_user = cached_function(cache, source, ttl=60)
    backend.down = True
    await call(get_user, 1)

    clock.now += elapsed
    await call(get_user, 1)

    assert source.calls == loads


def test_the_fallback_answers_a_tagged_result_whose_write_failed() -> None:
    events: list[CallEvent] = []
    backend = _WritesFail()
    cache = Cache(backend, hooks=[RecordingHook(events=events)], fallback=Fallback(MemoryBackend()))
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])
    get_user(1)
    get_user.delete(1)
    backend.writes_broken = True

    get_user(1)
    backend.down = True
    user = get_user(1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 2
    assert results(events)[-1] is CacheStatus.FALLBACK


# What is stored, and how


async def test_store_when_skips_the_results_it_refuses(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    source = Source()
    get_user = cached_function(cache, source, ttl=60, store=Store(when=lambda user: user["version"] > 1))

    await call(get_user, 1)
    await call(get_user, 1)

    assert source.calls == 2


@pytest.mark.parametrize(("max_bytes", "loads"), [(8, 2), (1024, 1)], ids=["over it", "under it"])
async def test_store_max_bytes_skips_a_larger_result(side: Side, max_bytes: int, loads: int) -> None:
    cache = side.new_cache(side.memory())
    source = Source()
    get_user = cached_function(cache, source, ttl=60, store=Store(max_bytes=max_bytes))

    await call(get_user, 1)
    await call(get_user, 1)

    assert source.calls == loads


async def test_typed_results_read_back_as_their_type() -> None:
    cache = AsyncCache(AsyncMemoryBackend(), codec=MsgspecJSONCodec())

    @cache(ttl=60)
    async def get_user(user_id: int) -> User:
        return User(user_id, "Ann")

    await get_user(1)
    user = await get_user(1)

    assert user == User(1, "Ann")


async def test_a_changed_value_type_makes_old_entries_misses(side: Side) -> None:
    backend = side.memory()
    loads: list[str] = []

    def before() -> _Before:
        loads.append("before")
        return _Before("ann")

    def after() -> _After:
        loads.append("after")
        return _After("ann", "ann@example.com")

    deploys = [side.function(before), side.function(after), side.function(after)]

    for function in deploys:
        cache = side.new_cache(backend, codec=MsgspecJSONCodec())
        await call(cache(ttl=60, key="user")(function))
        await close(cache)

    assert loads == ["before", "after"]


async def test_a_function_without_a_return_annotation_is_cached(side: Side, new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    calls = 0

    def get_user(user_id):  # type: ignore[no-untyped-def]  # noqa: ANN001, ANN202 - what the test is about
        nonlocal calls
        calls += 1
        return {"id": user_id}

    cached = cache(ttl=60)(side.function(get_user))

    users = [await call(cached, 1), await call(cached, 1)]

    assert users == [{"id": 1}] * 2
    assert calls == 1


async def test_a_miss_answers_with_the_result_itself(side: Side, new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    user = {"id": 1}
    users = {1: user}

    def get_user(user_id: int) -> dict[str, int]:
        return users[user_id]

    cached = cache(ttl=60)(side.function(get_user))

    first, second = await call(cached, 1), await call(cached, 1)

    assert first is user
    assert second == user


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


async def test_tags_and_rate_limits_work_beside_a_compressor() -> None:
    backend = AsyncMemoryBackend()
    cache, limiter = AsyncCache(backend, compressor=GzipCompressor()), AsyncRateLimiter(backend)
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


# Templates


async def test_methods_are_cached_without_self_in_the_key() -> None:
    cache = AsyncCache(AsyncMemoryBackend())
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


async def test_a_parameter_named_cls_is_a_part_of_the_key() -> None:
    cache = AsyncCache(AsyncMemoryBackend())

    @cache(ttl=60)
    async def by_class(cls: str) -> str:
        return cls

    answers = [await by_class("a"), await by_class("b")]

    assert answers == ["a", "b"]


async def test_an_enum_and_its_value_have_keys_of_their_own() -> None:
    cache = AsyncCache(AsyncMemoryBackend())

    @cache(ttl=60)
    async def describe(color: Color | int) -> str:
        return str(color)

    answers = [await describe(Color.RED), await describe(1)]

    assert answers == ["Color.RED", "1"]


async def test_the_default_key_refuses_arguments_without_a_stable_repr() -> None:
    cache = AsyncCache(AsyncMemoryBackend())

    @cache(ttl=60)
    async def count(items: object) -> int:
        return len(str(items))

    with pytest.raises(TypeError, match="key="):
        await count(object())


# Batches


async def test_no_cache_loads_and_stores_what_it_loaded_for_the_calls_after_it(new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60)
    await call(get_user, 1)
    source.version = 2

    with pashe.no_cache():
        refreshed = await call(get_user, 1)
    after = await call(get_user, 1)

    assert refreshed == after == {"id": 1, "version": 2}
    assert source.calls == 2


async def test_get_finds_nothing_in_no_cache(new_process_cache: NewCache) -> None:
    cache, source = new_process_cache(), Source()
    get_user = cached_function(cache, source, ttl=60)
    await call(get_user, 1)

    with pashe.no_cache():
        found = await call(get_user.get, 1)

    assert found is None


async def test_a_batch_loads_every_item_in_no_cache(new_process_cache: NewCache) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(new_process_cache(), asked)
    await call(get_items, [1, 2])

    with pashe.no_cache():
        await call(get_items, [1, 2])
    await call(get_items, [1, 2])

    assert asked == [[1, 2], [1, 2]]


async def test_a_batch_does_not_keep_what_it_loaded_while_an_item_was_deleted(side: Side) -> None:
    cache = side.new_cache()
    asked: list[list[int]] = []
    deleted, other = keys_apart("item:{}")
    get_items: Any = None

    def load(ids: list[int]) -> dict[int, int]:
        asked.append(ids)
        return {item_id: item_id * 10 for item_id in ids}

    async def aload(ids: list[int]) -> dict[int, int]:
        if not asked:
            await get_items.delete([deleted])
        return load(ids)

    def load_while_deleted(ids: list[int]) -> dict[int, int]:
        if not asked:
            get_items.delete([deleted])
        return load(ids)

    batch: Any = cache.batch(ttl=60, key="item:{}")
    get_items = batch(aload if side.is_async else load_while_deleted)

    first = await call(get_items, [deleted, other])
    await call(get_items, [deleted, other])
    await call(get_items, [deleted, other])

    assert first == {deleted: deleted * 10, other: other * 10}
    assert asked == [[deleted, other], [deleted]]


async def test_a_batch_loads_only_the_missing_items(new_process_cache: NewCache) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(new_process_cache(), asked, left_out=frozenset({3}))
    await call(get_items, [1, 2])

    items = await call(get_items, [1, 2, 3])

    assert items == {1: 10, 2: 20}
    assert asked == [[1, 2], [3]]


async def test_invalidate_all_of_a_batch_makes_every_item_load_again(new_process_cache: NewCache) -> None:
    asked: list[list[int]] = []
    get_items = batch_function(new_process_cache(), asked)
    await call(get_items, [1, 2])

    await call(get_items.invalidate_all)
    await call(get_items, [1, 2])

    assert asked == [[1, 2], [1, 2]]


async def test_a_batch_answers_from_the_fallback_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    asked: list[list[int]] = []
    get_items = batch_function(side.new_cache(backend, fallback=Fallback(side.memory())), asked)
    backend.down = True
    await call(get_items, [1, 2])

    items = await call(get_items, [1, 2, 3])

    assert items == {1: 10, 2: 20, 3: 30}
    assert asked == [[1, 2], [3]]


async def test_a_batch_loads_and_reports_while_the_backend_fails(side: Side) -> None:
    errors: list[ErrorEvent] = []
    backend = side.failing_memory()
    asked: list[list[int]] = []
    get_items = batch_function(side.new_cache(backend, hooks=[RecordingHook(errors=errors)]), asked)
    backend.down = True

    items = [await call(get_items, [1]), await call(get_items, [1])]

    assert items == [{1: 10}] * 2
    assert asked == [[1], [1]]
    assert errors
    assert all(isinstance(event.error, BackendError) for event in errors)


def test_a_batch_keeps_in_the_fallback_what_it_could_not_write() -> None:
    backend = _WritesFail()
    asked: list[list[int]] = []
    get_items = batch_function(Cache(backend, fallback=Fallback(MemoryBackend())), asked)
    backend.writes_broken = True

    get_items([1])
    backend.down = True
    items = get_items([1])

    assert items == {1: 10}
    assert asked == [[1]]


async def test_a_tag_of_an_item_makes_its_batch_result_a_miss(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    asked: list[list[int]] = []
    get_items = batch_function(cache, asked, tags=("item:{}", "items"))
    await call(get_items, [1, 2])

    await call(cache.invalidate_tags, "item:1")
    items = await call(get_items, [1, 2])

    assert items == {1: 10, 2: 20}
    assert asked == [[1, 2], [1]]


async def test_a_batch_answers_stale_results_when_its_load_fails(new_process_cache: NewCache, clock: Clock) -> None:
    error_events: list[ErrorEvent] = []
    errors: list[Exception] = []
    asked: list[list[int]] = []
    cache = new_process_cache(clock=clock, hooks=[RecordingHook(errors=error_events)])
    get_items = batch_function(cache, asked, stale=Stale(if_error=600), errors=errors)
    await call(get_items, [1, 2])
    clock.now += 61
    errors.append(ConnectionError("the source is down"))

    items = await call(get_items, [1, 2])

    assert items == {1: 10, 2: 20}
    assert [(event.operation, type(event.error)) for event in error_events] == [(Operation.LOAD, ConnectionError)]


async def test_a_batch_raises_when_an_item_it_loads_has_no_stale_result(
    new_process_cache: NewCache,
    clock: Clock,
) -> None:
    errors: list[Exception] = []
    get_items = batch_function(new_process_cache(clock=clock), [], stale=Stale(if_error=600), errors=errors)
    await call(get_items, [1])
    clock.now += 61
    errors.append(ConnectionError("the source is down"))

    with pytest.raises(ConnectionError):
        await call(get_items, [1, 2])


async def test_a_batch_answers_stale_while_revalidate_at_once_and_refreshes_its_items_in_one_load(
    new_process_cache: NewCache,
    clock: Clock,
) -> None:
    events: list[CallEvent] = []
    asked: list[list[int]] = []
    cache = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)])
    get_items = batch_function(cache, asked, stale=Stale(while_revalidate=600))
    await call(get_items, [1, 2])
    clock.now += 61

    answered = await call(get_items, [1, 2])
    await close(cache)  # waits for the refresh in the background

    assert answered == {1: 10, 2: 20}
    assert asked == [[1, 2], [1, 2]]
    assert results(events)[2:] == [CacheStatus.STALE_WHILE_REVALIDATE] * 2


async def test_a_batch_refreshes_early_the_items_in_the_last_seconds_of_their_ttl(
    new_process_cache: NewCache,
    clock: Clock,
) -> None:
    asked: list[list[int]] = []
    cache = new_process_cache(clock=clock)
    get_items = batch_function(cache, asked, stampede=Stampede(refresh_early=10))
    await call(get_items, [1])
    clock.now += 30
    await call(get_items, [1, 2])
    clock.now += 25

    await call(get_items, [1, 2])
    await close(cache)

    # 1 was due at 55 s, 2 not yet: stored at 30 s
    assert asked == [[1], [2], [1]]


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_slow_batch_answers_with_stale_results_and_stores_its_load_later(
    new_process_cache: NewCache,
    clock: Clock,
) -> None:
    events: list[CallEvent] = []
    cache = new_process_cache(clock=clock, hooks=[RecordingHook(events=events)])
    assert isinstance(cache, AsyncCache)
    version = 0

    @cache.batch(ttl=60, key="item:{}", stale=Stale(if_slow=IfSlow(600, after=0.05)))
    async def get_items(ids: list[int]) -> dict[int, int]:
        if version:
            await asyncio.sleep(0.3)
        return {item_id: item_id * 10 + version for item_id in ids}

    await get_items([1, 2])
    clock.now += 61
    version = 1

    answered = await get_items([1, 2])
    await cache.close()  # waits for the load in the background
    later = new_process_cache(clock=clock)
    assert isinstance(later, AsyncCache)

    @later.batch(ttl=60, key="item:{}")
    async def read_items(ids: list[int]) -> dict[int, int]:  # noqa: ARG001 - the signature of a batch function
        return {}

    stored = await read_items.get([1, 2])

    assert answered == {1: 10, 2: 20}
    assert results(events)[2:] == [CacheStatus.STALE_IF_SLOW] * 2
    assert stored == {1: 11, 2: 21}


async def test_a_batch_under_lock_ttl_loads_once_for_all_processes() -> None:
    backend = AsyncMemoryBackend()
    asked: list[list[int]] = []

    def cached(cache: AsyncCache) -> AsyncCachedBatchFunction[int, int]:
        @cache.batch(ttl=60, key="item:{}", stampede=Stampede(lock_ttl=5))
        async def get_items(ids: list[int]) -> dict[int, int]:
            asked.append(ids)
            await asyncio.sleep(0.05)
            return {item_id: item_id * 10 for item_id in ids}

        return get_items

    first, second = cached(AsyncCache(backend)), cached(AsyncCache(backend))

    answers = await asyncio.gather(first([1, 2]), second([2, 1]))

    assert list(answers) == [{1: 10, 2: 20}, {2: 20, 1: 10}]
    assert asked == [[1, 2]]


def test_batch_items_must_be_hashable() -> None:
    def by_lists(items: list[list[int]]) -> dict[list[int], int]:  # noqa: ARG001 - the signature of a batch function
        return {}

    # mypy refuses items a dict cannot hold as keys; strict mypy fails here if it stops refusing them
    Cache(MemoryBackend()).batch(ttl=60)(by_lists)  # type: ignore[type-var]


def test_a_batch_that_does_not_return_a_dict_is_refused_at_the_decorator() -> None:
    def by_ids(ids: list[int]) -> list[int]:
        return ids

    with pytest.raises(InvalidOptionsError, match=r"by_ids must return dict\[K, R\], not list\[int\]"):
        Cache(MemoryBackend()).batch(ttl=60)(by_ids)  # type: ignore[arg-type]  # the misfit it tests


# Options


@pytest.mark.parametrize("codec", json_codecs(), ids=lambda codec: type(codec).__name__)
def test_a_return_type_json_reads_back_as_another_is_refused_at_the_decorator(
    side: Side,
    new_process_cache: NewCache,
    codec: Codec,
) -> None:
    cache = new_process_cache(codec=codec, compressor=GzipCompressor())

    def get_plan(plan_id: int) -> _Plan:
        return _Plan(plan_id)

    with pytest.raises(InvalidOptionsError, match="reads _Plan back as another type"):
        cache(ttl=60)(side.function(get_plan))


def test_a_type_alias_whose_value_changed_makes_its_stored_results_a_miss() -> None:
    backend = MemoryBackend()

    def get_before(result_id: int) -> object:
        return [result_id]

    def get_after(result_id: int) -> object:
        return {"id": result_id}

    get_before.__annotations__["return"] = _Deploy.Result
    get_after.__annotations__["return"] = _NextDeploy.Result
    Cache(backend)(ttl=60, key="result:{result_id}")(get_before)(1)

    found = Cache(backend)(ttl=60, key="result:{result_id}")(get_after)(1)

    assert found == {"id": 1}


def test_a_lambda_without_a_key_is_refused_at_the_decorator() -> None:
    cache = Cache(MemoryBackend())

    with pytest.raises(InvalidOptionsError, match="lambda"):
        cache(ttl=60)(lambda user_id: user_id)


def test_a_return_type_not_defined_yet_is_refused_at_the_decorator(side: Side, new_process_cache: NewCache) -> None:
    cache = new_process_cache()

    def get_plan(plan_id: int) -> _Later:  # type: ignore[name-defined]  # noqa: F821 - the name it tests
        return _Plan(plan_id)

    with pytest.raises(InvalidOptionsError, match="annotated with _Later, which is not defined yet"):
        cache(ttl=60)(side.function(get_plan))


async def test_a_codec_that_rebuilds_the_type_takes_it(side: Side, new_process_cache: NewCache) -> None:
    cache = new_process_cache(codec=MsgspecJSONCodec())

    def get_plan(plan_id: int) -> _Plan:
        return _Plan(plan_id)

    cached = cache(ttl=60)(side.function(get_plan))
    await call(cached, 1)

    plan = await call(cached, 1)

    assert plan == _Plan(1)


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
        (GzipCompressor(min_bytes=100), "a", False),
        (GzipCompressor(min_bytes=100), "a" * 1000, True),
        (_Growing(), "a" * 1000, False),
    ],
    ids=["shorter than min_bytes", "from min_bytes", "one compression would grow"],
)
def test_a_value_is_compressed_from_min_bytes_and_only_if_it_shrinks(
    compressor: Compressor,
    value: str,
    *,
    compressed: bool,
) -> None:
    backend = MemoryBackend()
    cache = Cache(backend, compressor=compressor)

    @cache(ttl=60, key="k")
    def load() -> str:
        return value

    load()

    raw = backend.get("k")
    assert raw is not None
    assert raw.endswith(f'"{value}"'.encode()) is not compressed
    assert load() == value


def test_an_entry_of_the_format_before_is_a_miss() -> None:
    backend, source = MemoryBackend(), Source()
    cache = Cache(backend)
    get_user = cached_function(cache, source, ttl=60, key="user")
    # as pashe wrote it before the payload had a flag
    backend.set("user", b"\x02" + b"\x00" * 19 + b'{"id": 1}')

    get_user(1)

    assert source.calls == 1


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: Cache(MemoryBackend())(ttl=-1), "ttl is -1"),
        (lambda: Cache(MemoryBackend())(ttl=0), "no result would ever be stored"),
        (lambda: IfSlow(600, after=0), r"IfSlow\.after is 0"),
        (lambda: IfSlow(0, after=1), r"IfSlow\.stale_for is 0"),
        (lambda: IfError(-1), r"IfError\.stale_for is -1"),
        (lambda: Stale(if_error=0), r"IfError\.stale_for is 0"),
        (lambda: Stale(while_revalidate=-1), r"Stale\.while_revalidate is -1"),
        (lambda: Stampede(refresh_early=-1), r"Stampede\.refresh_early is -1"),
        (lambda: XFetch(beta=0), r"XFetch\.beta is 0"),
        (lambda: Cache(MemoryBackend())(ttl=10, stampede=Stampede(refresh_early=10)), "must be shorter"),
        (
            lambda: Cache(MemoryBackend())(ttl=60, stampede=Stampede(refresh_early=40, jitter=0.5)),
            "jitter counted",
        ),
        (lambda: Cache(MemoryBackend())(ttl=float("nan")), "ttl is nan"),
        (lambda: Stale(while_revalidate=float("inf")), r"Stale\.while_revalidate is inf"),
        (lambda: XFetch(beta=float("nan")), r"XFetch\.beta is nan"),
        (lambda: Stampede(jitter=1.5), r"Stampede\.jitter is 1\.5"),
        (lambda: Load(max_at_once=-1), r"Load\.max_at_once is -1"),
        (lambda: Load(timeout=-1), r"Load\.timeout is -1"),
        (lambda: NotFound(30), r"NotFound\.on is empty"),
        (lambda: NotFound(on=(ValueError,)), r"NotFound\.ttl is 0"),
        (lambda: Store(slower_than=-1), r"Store\.slower_than is -1"),
        (lambda: Store(max_bytes=0), r"Store\.max_bytes is 0"),
        (lambda: Fallback(MemoryBackend(), ttl=0), r"Fallback\.ttl is 0"),
        (lambda: Stale(refresh_timeout=0), r"Stale\.refresh_timeout is 0"),
        (lambda: Backoff(first=0), r"Backoff\.first is 0"),
        (lambda: Backoff(first=10, longest=5), r"Backoff\.longest is 5 and Backoff\.first is 10"),
        (lambda: SQLiteBackend(":memory:", timeout=-1), "timeout is -1"),
    ],
)
def test_options_that_cannot_work_together_are_refused(make: Callable[[], object], message: str) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        make()


def test_a_duration_as_if_error_answers_every_error_for_that_long() -> None:
    stale = Stale(if_error=timedelta(minutes=10))

    assert stale.if_error == IfError(600)


@pytest.mark.parametrize(
    "make",
    [lambda: Cache(MemoryBackend())(ttl=True), lambda: Load(max_at_once=True), lambda: Stampede(jitter=True)],
    ids=["ttl", "max_at_once", "jitter"],
)
def test_a_bool_is_no_number_of_an_option(make: Callable[[], object]) -> None:
    with pytest.raises(TypeError, match="not bool"):
        make()


def test_a_lock_across_processes_over_a_memory_backend_warns(side: Side) -> None:
    cache = side.new_cache()

    with pytest.warns(OneProcessWarning, match="share_loads already shares it"):
        cache(ttl=60, stampede=Stampede(lock_ttl=5))


def test_locks_over_a_memory_backend_warn(side: Side) -> None:
    with pytest.warns(OneProcessWarning, match="a lock one worker holds doesn't hold off another"):
        side.new_locks()


def test_a_rate_limiter_over_a_memory_backend_warns(side: Side) -> None:
    with pytest.warns(OneProcessWarning, match="each worker lets the whole limit through"):
        side.new_limiter()


def test_locks_and_a_rate_limiter_over_a_shared_backend_are_taken_as_they_are(tmp_path: Path) -> None:
    backend = SQLiteBackend(tmp_path / "cache.db")

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        Locks(backend)
        RateLimiter(backend)

    backend.close()


def test_a_lock_across_processes_over_sqlite_in_memory_warns() -> None:
    cache = Cache(SQLiteBackend(":memory:"))

    with pytest.warns(OneProcessWarning, match="the backend lives in this process"):
        cache(ttl=60, stampede=Stampede(lock_ttl=5))

    cache.close()


def test_a_fallback_over_the_backend_of_the_cache_is_refused() -> None:
    backend = MemoryBackend()

    with pytest.raises(InvalidOptionsError, match="it fails with it"):
        Cache(backend, fallback=Fallback(backend))


def test_a_lock_across_processes_over_a_shared_backend_is_taken_as_it_is(tmp_path: Path) -> None:
    cache = Cache(SQLiteBackend(tmp_path / "cache.db"))

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cache(ttl=60, stampede=Stampede(lock_ttl=5))

    cache.close()


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (
            lambda: Cache(MemoryBackend())(ttl=_as_untyped("60")),
            "ttl must be int or float or timedelta or a function, not str",
        ),
        (lambda: Cache(MemoryBackend())(ttl=60, tags=_as_untyped("users")), "tags must be list or tuple, not str"),
        (lambda: Cache(MemoryBackend())(ttl=60, tags=_as_untyped(["users", 1])), r"tags\[1\] must be str, not int"),
        (
            lambda: IfError(_as_untyped("60")),
            "IfError.stale_for must be int or float or timedelta, not str",
        ),
        (
            lambda: IfError(60, on=_as_untyped([ValueError])),
            "IfError.on must be a class of exceptions, such as ValueError, or a tuple of them",
        ),
        (
            lambda: NotFound(30, on=_as_untyped((ValueError, 1))),
            "NotFound.on must be a class of exceptions, such as ValueError, or a tuple of them, not 1",
        ),
        (
            lambda: NotFound(30, on=_as_untyped([ValueError])),
            "NotFound.on must be a class of exceptions, such as ValueError, or a tuple of them",
        ),
        (
            lambda: Cache(MemoryBackend(), fallback=_as_untyped(Fallback(AsyncMemoryBackend()))),
            "Fallback.backend must be Backend, not AsyncMemoryBackend",
        ),
    ],
)
def test_options_are_checked_against_their_types(make: Callable[[], object], message: str) -> None:
    with pytest.raises(TypeError, match=message):
        make()


def test_a_function_of_the_other_side_is_refused() -> None:
    def get_user(user_id: int) -> int:
        return user_id

    async def aget_user(user_id: int) -> int:
        return user_id

    with pytest.raises(TypeError, match="AsyncCache"):
        Cache(MemoryBackend())(ttl=60)(aget_user)
    with pytest.raises(TypeError, match="Cache"):
        AsyncCache(AsyncMemoryBackend())(ttl=60)(get_user)  # type: ignore[arg-type]


def test_a_function_without_a_name_is_refused() -> None:
    def add(first: int, second: int) -> int:
        return first + second

    with pytest.raises(TypeError, match="no name"):
        Cache(MemoryBackend())(ttl=60)(functools.partial(add, 1))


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


class _TickingClock:
    """Wall-clock seconds that go on by a second each time they are read."""

    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        self.now += 1
        return self.now


class _WritesFail(FailingMemoryBackend):
    """Reads work until down is set; writes fail while writes_broken is."""

    def __init__(self) -> None:
        super().__init__()

        self.writes_broken = False

    @override
    def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        if self.writes_broken:
            msg = "the backend refuses writes"
            raise BackendError(msg)
        super().set(key, value, ttl=ttl)

    @override
    def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if self.writes_broken:
            msg = "the backend refuses writes"
            raise BackendError(msg)
        super().set_many(values, ttl=ttl)


class _Deploy:
    """A deploy."""

    type Result = list[int]


class _NextDeploy:
    """The next deploy: Result is of the same name, for another type."""

    type Result = dict[str, int]


def _rename(
    cache: EitherCache,
    side: Side,
    error: Exception | None = None,
) -> Callable[[int], object]:
    """Return a write of user_id of the side that invalidates its tag, and raises error if one is given."""

    def write(user_id: int) -> None:  # noqa: ARG001 - the tag is filled from it
        if error is not None:
            raise error

    return cache.invalidates(tags=["user:{user_id}"])(side.function(write))


def _as_untyped(value: object) -> Any:
    return value


async def test_a_function_takes_the_options_of_the_cache_it_leaves_out(side: Side, clock: Clock) -> None:
    source = Source()
    cache = side.new_cache(side.memory(clock=clock), ttl=60, stale=Stale(while_revalidate=30), clock=clock)
    get_user = cached_function(cache, source)
    await call(get_user, 1)
    source.version = 2

    clock.now += 70
    stale = await call(get_user, 1)

    assert stale["version"] == 1


async def test_an_option_of_the_function_wins_over_that_of_the_cache(side: Side, clock: Clock) -> None:
    source = Source()
    cache = side.new_cache(side.memory(clock=clock), ttl=600, clock=clock)
    get_user = cached_function(cache, source, ttl=10)
    await call(get_user, 1)

    clock.now += 11
    await call(get_user, 1)

    assert source.calls == 2


def test_a_function_with_no_ttl_of_its_own_or_of_the_cache_is_refused(side: Side) -> None:
    with pytest.raises(InvalidOptionsError, match="ttl is given neither"):
        side.new_cache()()
