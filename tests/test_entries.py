"""Entries found by keys of yours: the calls of a cached function, with no function to decorate."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

from pashe import AsyncCache
from pashe.errors import BackendError, InvalidOptionsError
from pashe.options import Fallback, Stampede
from tests.harness.helpers import LOOP_BLOCK_SECONDS, Source, call

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import Clock, NewCache, Side

type User = dict[str, int]


def _load(side: Side, source: Source, user_id: int) -> Callable[[], Any]:  # a def or an async def, as side is
    """A function of no arguments of the side that asks source for user_id."""
    if side.is_async:

        async def load_async() -> User:
            return source(user_id)

        return load_async

    def load() -> User:
        return source(user_id)

    return load


async def test_get_or_load_loads_once_and_answers_from_the_cache(new_process_cache: NewCache, side: Side) -> None:
    users = new_process_cache().entries("users", dict[str, int], ttl=60)
    source = Source()

    first = await call(users.get_or_load, "user:1", _load(side, source, 1))
    second = await call(users.get_or_load, "user:1", _load(side, source, 1))

    assert first == second == {"id": 1, "version": 1}
    assert source.calls == 1


async def test_a_tag_of_an_entry_makes_it_load_again(new_process_cache: NewCache, side: Side) -> None:
    cache = new_process_cache()
    users = cache.entries("users", dict[str, int], ttl=60)
    source = Source()
    await call(users.get_or_load, "user:1", _load(side, source, 1), tags=["user:1"])

    await call(cache.invalidate_tags, "user:1")
    await call(users.get_or_load, "user:1", _load(side, source, 1), tags=["user:1"])

    assert source.calls == 2


async def test_set_get_and_delete_find_the_value_by_its_key_and_tags(side: Side) -> None:
    flags = side.new_cache(side.memory()).entries("flags", dict[str, bool], ttl=30)
    await call(flags.set, "checkout", {"new_flow": True}, tags=["flags"])

    found = await call(flags.get, "checkout", tags=["flags"])
    untagged = await call(flags.get, "checkout")  # stored with other tags: a miss
    removed = await call(flags.delete, "checkout")

    assert (found, untagged, removed) == ({"new_flow": True}, None, True)
    assert await call(flags.get, "checkout", tags=["flags"]) is None


async def test_invalidate_all_of_entries_leaves_other_entries(side: Side) -> None:
    cache = side.new_cache(side.memory())
    users = cache.entries("users", dict[str, int], ttl=60)
    teams = cache.entries("teams", dict[str, int], ttl=60)
    await call(users.set, "1", {"id": 1})
    await call(teams.set, "1", {"id": 7})

    await call(users.invalidate_all)

    assert await call(users.get, "1") is None
    assert await call(teams.get, "1") == {"id": 7}


@pytest.mark.parametrize(("key", "tags"), [("__lock:a", ()), ("user:1", ("__all",))], ids=["key", "tag"])
async def test_a_key_or_a_tag_like_those_of_the_cache_own_is_refused(
    side: Side, key: str, tags: tuple[str, ...]
) -> None:
    users = side.new_cache(side.memory()).entries("users", dict[str, int], ttl=60)

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        await call(users.get, key, tags=tags)


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_the_calls_of_one_entries_share_a_load(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    users = cache.entries("users", int, ttl=60, stampede=Stampede(share_loads=True))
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


# The API of a store of values


async def test_a_ttl_given_with_set_takes_the_place_of_the_ttl_of_the_entries(side: Side, clock: Clock) -> None:
    flags = side.new_cache(side.memory(clock=clock), clock=clock).entries("flags", str, ttl=60)
    await call(flags.set, "short", "on", ttl=5)
    await call(flags.set, "long", "on")

    clock.now += 10

    assert (await call(flags.get, "short"), await call(flags.get, "long")) == (None, "on")


async def test_many_values_go_and_come_in_one_call_each(new_process_cache: NewCache) -> None:
    rates = new_process_cache().entries("rates", float, ttl=60)

    await call(rates.set_many, {"EUR": 1.08, "GBP": 1.27}, tags=["rates"])
    found = await call(rates.get_many, ["EUR", "GBP", "JPY"], tags=["rates"])

    assert found == {"EUR": 1.08, "GBP": 1.27}


async def test_add_stores_only_when_no_value_answers(side: Side, clock: Clock) -> None:
    jobs = side.new_cache(side.memory(clock=clock), clock=clock).entries("jobs", str, ttl=60)

    first = await call(jobs.add, "export", "worker 1")
    taken = await call(jobs.add, "export", "worker 2")
    clock.now += 61
    after_expiry = await call(jobs.add, "export", "worker 3")

    assert (first, taken, after_expiry) == (True, False, True)
    assert await call(jobs.get, "export") == "worker 3"


async def test_add_takes_the_key_of_an_invalidated_value(new_process_cache: NewCache) -> None:
    jobs = new_process_cache().entries("jobs", str, ttl=60)
    await call(jobs.add, "export", "worker 1")

    await call(jobs.invalidate_all)
    added = await call(jobs.add, "export", "worker 2")

    assert added
    assert await call(jobs.get, "export") == "worker 2"


async def test_of_two_processes_that_add_one_key_one_stores(new_process_cache: NewCache) -> None:
    first = new_process_cache().entries("jobs", str, ttl=60)
    second = new_process_cache().entries("jobs", str, ttl=60)

    added = [await call(first.add, "export", "first"), await call(second.add, "export", "second")]

    assert added == [True, False]


async def test_touch_makes_a_value_fresh_for_its_new_ttl(side: Side, clock: Clock) -> None:
    sessions = side.new_cache(side.memory(clock=clock), clock=clock).entries("sessions", str, ttl=60)
    await call(sessions.set, "abc", "ada")

    touched = [await call(sessions.touch, "abc", ttl=600), await call(sessions.touch, "gone")]
    clock.now += 300

    assert touched == [True, False]
    assert await call(sessions.get, "abc") == "ada"


# A backend that fails


async def test_with_a_fallback_get_and_set_go_on_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    flags = side.new_cache(backend, fallback=Fallback(side.memory())).entries("flags", str, ttl=60)
    backend.down = True

    await call(flags.set, "banner", "on")
    await call(flags.set_many, {"promo": "off"})

    assert await call(flags.get, "banner") == "on"
    assert await call(flags.get_many, ["banner", "promo"]) == {"banner": "on", "promo": "off"}


async def test_without_a_fallback_get_and_set_raise_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    flags = side.new_cache(backend).entries("flags", str, ttl=60)
    backend.down = True

    with pytest.raises(BackendError):
        await call(flags.set, "banner", "on")
    with pytest.raises(BackendError):
        await call(flags.get, "banner")


async def test_add_raises_while_the_backend_fails_even_with_a_fallback(side: Side) -> None:
    backend = side.failing_memory()
    jobs = side.new_cache(backend, fallback=Fallback(side.memory())).entries("jobs", str, ttl=60)
    backend.down = True

    with pytest.raises(BackendError):
        await call(jobs.add, "export", "worker 1")
