"""Entries found by keys of yours: the calls of a cached function, with no function to decorate."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

from pashe import AsyncCache
from pashe.errors import InvalidOptionsError
from pashe.options import Stampede
from tests.harness.helpers import LOOP_BLOCK_SECONDS, Source, call

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import NewCache, Side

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
