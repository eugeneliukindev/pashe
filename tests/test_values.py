"""Values found by keys of yours: the calls of a cached function, with no function to decorate."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

from pashe import AsyncCache
from pashe.errors import BackendError, InvalidOptionsError
from pashe.options import Fallback, IfError, Stale, Stampede
from tests.harness.helpers import LOOP_BLOCK_SECONDS, Source, call

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import Clock, NewCache, Side

type User = dict[str, int]


async def test_get_or_load_loads_once_and_answers_from_the_cache(new_process_cache: NewCache, side: Side) -> None:
    users = new_process_cache().values("users", dict[str, int], ttl=60)
    source = Source()

    first = await call(users.get_or_load, "user:1", _load(side, source, 1))
    second = await call(users.get_or_load, "user:1", _load(side, source, 1))

    assert first == second == {"id": 1, "version": 1}
    assert source.calls == 1


async def test_a_tag_of_a_value_makes_it_load_again(new_process_cache: NewCache, side: Side) -> None:
    cache = new_process_cache()
    users = cache.values("users", dict[str, int], ttl=60, tags=["tag:{key}"])
    source = Source()
    await call(users.get_or_load, "user:1", _load(side, source, 1))

    await call(cache.invalidate_tags, "tag:user:1")
    await call(users.get_or_load, "user:1", _load(side, source, 1))

    assert source.calls == 2


async def test_set_get_and_delete_find_the_value_by_its_key(side: Side) -> None:
    flags = side.new_cache(side.memory()).values("flags", dict[str, bool], ttl=30)
    before = await call(flags.get, "checkout")

    await call(flags.set, "checkout", {"new_flow": True})
    found = await call(flags.get, "checkout")
    removed = [await call(flags.delete, "checkout"), await call(flags.delete, "checkout")]

    assert (before, found) == (None, {"new_flow": True})
    assert removed == [True, False]
    assert await call(flags.get, "checkout") is None


async def test_the_tags_made_from_a_key_reach_its_value_alone(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    users = cache.values("users", str, ttl=60, tags=["users", "user:{key}"])
    await call(users.set_many, {"1": "Ada", "2": "Grace"})

    await call(cache.invalidate_tags, "user:1")
    after_one = await call(users.get_many, ["1", "2"])
    await call(cache.invalidate_tags, "users")

    assert after_one == {"2": "Grace"}
    assert await call(users.get_many, ["1", "2"]) == {}


@pytest.mark.parametrize("tag", ["user:{user_id}", "user:{}", "{0}"])
def test_a_tag_of_anything_but_the_key_is_refused(side: Side, tag: str) -> None:
    cache = side.new_cache(side.memory())

    with pytest.raises(InvalidOptionsError, match=r"a tag of values is made from \{key\} alone"):
        cache.values("users", str, ttl=60, tags=[tag])


async def test_delete_many_deletes_each_key_once(new_process_cache: NewCache) -> None:
    rates = new_process_cache().values("rates", float, ttl=60)
    await call(rates.set_many, {"EUR": 1.08, "GBP": 1.27, "JPY": 0.0065})

    removed = await call(rates.delete_many, ["EUR", "GBP", "GBP", "CHF"])

    assert removed == 2
    assert await call(rates.get_many, ["EUR", "GBP", "JPY"]) == {"JPY": 0.0065}


async def test_invalidate_all_leaves_the_values_of_another_name(side: Side) -> None:
    cache = side.new_cache(side.memory())
    users = cache.values("users", dict[str, int], ttl=60)
    teams = cache.values("teams", dict[str, int], ttl=60)
    await call(users.set, "1", {"id": 1})
    await call(teams.set, "1", {"id": 7})

    await call(users.invalidate_all)

    assert await call(users.get, "1") is None
    assert await call(teams.get, "1") == {"id": 7}


async def test_a_key_like_those_of_the_cache_own_is_refused(side: Side) -> None:
    users = side.new_cache(side.memory()).values("users", dict[str, int], ttl=60)

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        await call(users.get, "__lock:a")


def test_a_tag_like_those_of_the_cache_own_is_refused(side: Side) -> None:
    cache = side.new_cache(side.memory())

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        cache.values("users", str, ttl=60, tags=["__all"])


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_the_calls_of_one_object_share_a_load(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    assert isinstance(cache, AsyncCache)
    users = cache.values("users", int, ttl=60, stampede=Stampede(share_loads=True))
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


async def test_a_ttl_given_with_set_takes_the_place_of_the_ttl_of_the_values(side: Side, clock: Clock) -> None:
    flags = side.new_cache(side.memory(clock=clock), clock=clock).values("flags", str, ttl=60)
    await call(flags.set, "short", "on", ttl=5)
    await call(flags.set, "long", "on")

    clock.now += 10

    assert (await call(flags.get, "short"), await call(flags.get, "long")) == (None, "on")


async def test_many_values_go_and_come_in_one_call_each(new_process_cache: NewCache) -> None:
    rates = new_process_cache().values("rates", float, ttl=60)

    await call(rates.set_many, {"EUR": 1.08, "GBP": 1.27})
    found = await call(rates.get_many, ["EUR", "GBP", "JPY"])

    assert found == {"EUR": 1.08, "GBP": 1.27}


async def test_add_stores_only_when_no_value_answers(side: Side, clock: Clock) -> None:
    jobs = side.new_cache(side.memory(clock=clock), clock=clock).values("jobs", str, ttl=60)

    first = await call(jobs.add, "export", "worker 1")
    taken = await call(jobs.add, "export", "worker 2")
    clock.now += 61
    after_expiry = await call(jobs.add, "export", "worker 3")

    assert (first, taken, after_expiry) == (True, False, True)
    assert await call(jobs.get, "export") == "worker 3"


async def test_add_takes_the_key_of_an_invalidated_value(new_process_cache: NewCache) -> None:
    jobs = new_process_cache().values("jobs", str, ttl=60)
    await call(jobs.add, "export", "worker 1")

    await call(jobs.invalidate_all)
    added = await call(jobs.add, "export", "worker 2")

    assert added
    assert await call(jobs.get, "export") == "worker 2"


async def test_of_two_processes_that_add_one_key_one_stores(new_process_cache: NewCache) -> None:
    first = new_process_cache().values("jobs", str, ttl=60)
    second = new_process_cache().values("jobs", str, ttl=60)

    added = [await call(first.add, "export", "first"), await call(second.add, "export", "second")]

    assert added == [True, False]


async def test_touch_makes_a_value_fresh_for_its_new_ttl(side: Side, clock: Clock) -> None:
    sessions = side.new_cache(side.memory(clock=clock), clock=clock).values("sessions", str, ttl=60)
    await call(sessions.set, "abc", "ada")

    touched = [await call(sessions.touch, "abc", ttl=600), await call(sessions.touch, "gone")]
    clock.now += 300

    assert touched == [True, False]
    assert await call(sessions.get, "abc") == "ada"


@pytest.mark.parametrize("write", ["set", "add", "touch", "set_many"])
@pytest.mark.parametrize("ttl", [0, 5], ids=["stored for no time", "within refresh_early"])
async def test_a_ttl_the_values_would_refuse_is_refused_in_a_call(side: Side, write: str, ttl: float) -> None:
    flags = side.new_cache(side.memory()).values("flags", str, ttl=60, stampede=Stampede(refresh_early=10))
    await call(flags.set, "banner", "on")
    arguments = {"set": ("banner", "off"), "add": ("promo", "on"), "touch": ("banner",), "set_many": ({"a": "b"},)}

    with pytest.raises(InvalidOptionsError, match="ttl is"):
        await call(getattr(flags, write), *arguments[write], ttl=ttl)

    assert await call(flags.get, "banner") == "on"


async def test_a_ttl_of_zero_is_taken_with_a_stale_window(side: Side) -> None:
    flags = side.new_cache(side.memory()).values("flags", str, ttl=60, stale=Stale(if_error=IfError(stale_for=60)))

    await call(flags.set, "banner", "on", ttl=0)

    assert await call(flags.get, "banner") is None


# Templates in the backend


async def test_one_key_under_two_names_is_two_values(new_process_cache: NewCache) -> None:
    cache = new_process_cache()
    codes = cache.values("codes", str, ttl=60)
    names = cache.values("names", str, ttl=60)

    await call(codes.set, "1", "482913")
    before = await call(names.get_many, ["1"])
    await call(names.set, "1", "Ada")
    await call(names.delete_many, ["1"])

    assert before == {}
    assert await call(codes.get, "1") == "482913"


async def test_the_name_starts_the_key_in_the_backend(side: Side) -> None:
    backend = side.memory()
    codes = side.new_cache(backend, prefix="shop:").values("codes{v1}", str, ttl=60)

    await call(codes.set, "1", "482913")

    assert await call(backend.get, "shop:codes{v1}:1") is not None


@pytest.mark.parametrize("name", ["", "a:b", "__lock"])
def test_a_name_that_could_mix_up_keys_is_refused(side: Side, name: str) -> None:
    cache = side.new_cache(side.memory())

    with pytest.raises(InvalidOptionsError, match="starts the key of each value"):
        cache.values(name, str, ttl=60)


# A backend that fails


async def test_with_a_fallback_get_and_set_go_on_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    flags = side.new_cache(backend, fallback=Fallback(side.memory())).values("flags", str, ttl=60)
    backend.down = True

    await call(flags.set, "banner", "on")
    await call(flags.set_many, {"promo": "off"})

    assert await call(flags.get, "banner") == "on"
    assert await call(flags.get_many, ["banner", "promo"]) == {"banner": "on", "promo": "off"}


async def test_without_a_fallback_get_and_set_raise_while_the_backend_fails(side: Side) -> None:
    backend = side.failing_memory()
    flags = side.new_cache(backend).values("flags", str, ttl=60)
    backend.down = True

    with pytest.raises(BackendError):
        await call(flags.set, "banner", "on")
    with pytest.raises(BackendError):
        await call(flags.get, "banner")


async def test_set_raises_while_the_backend_fails_and_the_fallback_keeps_nothing(side: Side) -> None:
    backend, fallback = side.failing_memory(), side.failing_memory()
    flags = side.new_cache(backend, fallback=Fallback(fallback)).values("flags", str, ttl=60)
    backend.down = fallback.down = True

    with pytest.raises(BackendError):
        await call(flags.set, "banner", "on")
    with pytest.raises(BackendError):
        await call(flags.set_many, {"promo": "off"})


async def test_add_raises_while_the_backend_fails_even_with_a_fallback(side: Side) -> None:
    backend = side.failing_memory()
    jobs = side.new_cache(backend, fallback=Fallback(side.memory())).values("jobs", str, ttl=60)
    backend.down = True

    with pytest.raises(BackendError):
        await call(jobs.add, "export", "worker 1")


def _load(side: Side, source: Source, user_id: int) -> Callable[[], Any]:
    """A function of no arguments of the side that asks source for user_id."""
    if side.is_async:

        async def load_async() -> User:
            return source(user_id)

        return load_async

    def load() -> User:
        return source(user_id)

    return load


async def test_get_tells_a_stored_none_from_a_miss_by_its_default(side: Side) -> None:
    missing = object()
    values: Any = side.new_cache().values("maybe", int | None, ttl=60)  # type: ignore[arg-type]  # a union the codec reads, which type[R] cannot name
    await call(values.set, "none", None)

    stored = await call(values.get, "none", missing)
    miss = await call(values.get, "other", missing)

    assert (stored, miss) == (None, missing)
