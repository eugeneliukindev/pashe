"""Values found by keys of yours: the calls of a cached function, with no function to decorate."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError, InvalidOptionsError
from pashe.options import Fallback, Stale, Stampede
from tests.harness.helpers import AsyncFailingMemoryBackend, Clock, NewAsyncCache, Source

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


type User = dict[str, int]


async def test_get_or_load_loads_once_and_answers_from_the_cache(new_async_cache: NewAsyncCache) -> None:
    users = new_async_cache().values("users", dict[str, int], ttl=60)
    source = Source()

    first = await users.get_or_load("user:1", _load(source, 1))
    second = await users.get_or_load("user:1", _load(source, 1))

    assert first == second == {"id": 1, "version": 1}
    assert source.calls == 1


async def test_a_tag_of_a_value_makes_it_load_again(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    users = cache.values("users", dict[str, int], ttl=60, tags=["tag:{key}"])
    source = Source()
    await users.get_or_load("user:1", _load(source, 1))

    await cache.invalidate_tags("tag:user:1")
    await users.get_or_load("user:1", _load(source, 1))

    assert source.calls == 2


async def test_set_get_and_delete_find_the_value_by_its_key(new_async_cache: NewAsyncCache) -> None:
    flags = new_async_cache().values("flags", dict[str, bool], ttl=30)
    before = await flags.get("checkout")

    await flags.set("checkout", {"new_flow": True})
    found = await flags.get("checkout")
    removed = [await flags.delete("checkout"), await flags.delete("checkout")]

    assert (before, found) == (None, {"new_flow": True})
    assert removed == [True, False]
    assert await flags.get("checkout") is None


async def test_the_tags_made_from_a_key_reach_its_value_alone(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    users = cache.values("users", str, ttl=60, tags=["users", "user:{key}"])
    await users.set_many({"1": "Ada", "2": "Grace"})

    await cache.invalidate_tags("user:1")
    after_one = await users.get_many(["1", "2"])
    await cache.invalidate_tags("users")

    assert after_one == {"2": "Grace"}
    assert await users.get_many(["1", "2"]) == {}


@pytest.mark.parametrize(
    "tag",
    [
        pytest.param("user:{user_id}", id="a-named-argument"),
        pytest.param("user:{}", id="an-empty-field"),
        pytest.param("{0}", id="a-field-by-position"),
    ],
)
async def test_a_tag_of_anything_but_the_key_is_refused(new_async_cache: NewAsyncCache, tag: str) -> None:
    cache = new_async_cache()

    with pytest.raises(InvalidOptionsError, match=r"a tag of values is made from \{key\} alone"):
        cache.values("users", str, ttl=60, tags=[tag])


async def test_delete_many_deletes_each_key_once(new_async_cache: NewAsyncCache) -> None:
    rates = new_async_cache().values("rates", float, ttl=60)
    await rates.set_many({"EUR": 1.08, "GBP": 1.27, "JPY": 0.0065})

    removed = await rates.delete_many(["EUR", "GBP", "GBP", "CHF"])

    assert removed == 2
    assert await rates.get_many(["EUR", "GBP", "JPY"]) == {"JPY": 0.0065}


async def test_invalidate_all_leaves_the_values_of_another_name(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    users = cache.values("users", dict[str, int], ttl=60)
    teams = cache.values("teams", dict[str, int], ttl=60)
    await users.set("1", {"id": 1})
    await teams.set("1", {"id": 7})

    await users.invalidate_all()

    assert await users.get("1") is None
    assert await teams.get("1") == {"id": 7}


async def test_a_key_like_those_of_the_cache_own_is_refused(new_async_cache: NewAsyncCache) -> None:
    users = new_async_cache().values("users", dict[str, int], ttl=60)

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        await users.get("__lock:a")


async def test_a_tag_like_those_of_the_cache_own_is_refused(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    with pytest.raises(InvalidOptionsError, match="starts with '__'"):
        cache.values("users", str, ttl=60, tags=["__all"])


# The API of a store of values


async def test_a_ttl_given_with_set_takes_the_place_of_the_ttl_of_the_values(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    flags = new_async_cache(clock=clock).values("flags", str, ttl=60)
    await flags.set("short", "on", ttl=5)
    await flags.set("long", "on")

    clock.now += 10

    assert (await flags.get("short"), await flags.get("long")) == (None, "on")


async def test_many_values_go_and_come_in_one_call_each(new_async_cache: NewAsyncCache) -> None:
    rates = new_async_cache().values("rates", float, ttl=60)

    await rates.set_many({"EUR": 1.08, "GBP": 1.27})
    found = await rates.get_many(["EUR", "GBP", "JPY"])

    assert found == {"EUR": 1.08, "GBP": 1.27}


async def test_add_stores_only_when_no_value_answers(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    jobs = new_async_cache(clock=clock).values("jobs", str, ttl=60)

    first = await jobs.add("export", "worker 1")
    taken = await jobs.add("export", "worker 2")
    clock.now += 61
    after_expiry = await jobs.add("export", "worker 3")

    assert (first, taken, after_expiry) == (True, False, True)
    assert await jobs.get("export") == "worker 3"


async def test_add_takes_the_key_of_an_invalidated_value(new_async_cache: NewAsyncCache) -> None:
    jobs = new_async_cache().values("jobs", str, ttl=60)
    await jobs.add("export", "worker 1")

    await jobs.invalidate_all()
    added = await jobs.add("export", "worker 2")

    assert added
    assert await jobs.get("export") == "worker 2"


async def test_of_two_processes_that_add_one_key_one_stores(new_async_cache: NewAsyncCache) -> None:
    first = new_async_cache().values("jobs", str, ttl=60)
    second = new_async_cache().values("jobs", str, ttl=60)

    added = [await first.add("export", "first"), await second.add("export", "second")]

    assert added == [True, False]


async def test_touch_makes_a_value_fresh_for_its_new_ttl(new_async_cache: NewAsyncCache, clock: Clock) -> None:
    sessions = new_async_cache(clock=clock).values("sessions", str, ttl=60)
    await sessions.set("abc", "ada")

    touched = [await sessions.touch("abc", ttl=600), await sessions.touch("gone")]
    clock.now += 300

    assert touched == [True, False]
    assert await sessions.get("abc") == "ada"


@pytest.mark.parametrize(
    "write",
    [
        pytest.param("set", id="set"),
        pytest.param("add", id="add"),
        pytest.param("touch", id="touch"),
        pytest.param("set_many", id="set-many"),
    ],
)
@pytest.mark.parametrize(
    "ttl",
    [
        pytest.param(0, id="stored-for-no-time"),
        pytest.param(5, id="within-refresh-early"),
    ],
)
async def test_a_ttl_the_values_would_refuse_is_refused_in_a_call(
    new_async_cache: NewAsyncCache, write: str, ttl: float
) -> None:
    flags = new_async_cache().values("flags", str, ttl=60, stampede=Stampede(refresh_early=10))
    await flags.set("banner", "on")
    arguments = {"set": ("banner", "off"), "add": ("promo", "on"), "touch": ("banner",), "set_many": ({"a": "b"},)}

    with pytest.raises(InvalidOptionsError, match="ttl is"):
        await getattr(flags, write)(*arguments[write], ttl=ttl)

    assert await flags.get("banner") == "on"


async def test_a_ttl_of_zero_is_taken_with_a_stale_window(new_async_cache: NewAsyncCache) -> None:
    flags = new_async_cache().values("flags", str, ttl=60, stale=Stale(if_error=60))

    await flags.set("banner", "on", ttl=0)

    assert await flags.get("banner") is None


# Templates in the backend


async def test_one_key_under_two_names_is_two_values(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    codes = cache.values("codes", str, ttl=60)
    names = cache.values("names", str, ttl=60)

    await codes.set("1", "482913")
    before = await names.get_many(["1"])
    await names.set("1", "Ada")
    await names.delete_many(["1"])

    assert before == {}
    assert await codes.get("1") == "482913"


async def test_the_name_starts_the_key_in_the_backend() -> None:
    backend = AsyncMemoryBackend()
    codes = AsyncCache(backend, prefix="shop:").values("codes{v1}", str, ttl=60)

    await codes.set("1", "482913")

    assert await backend.get("shop:codes{v1}:1") is not None


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("", id="empty"),
        pytest.param("a:b", id="with-the-separator-of-keys"),
        pytest.param("__lock", id="the-prefix-of-locks"),
    ],
)
async def test_a_name_that_could_mix_up_keys_is_refused(new_async_cache: NewAsyncCache, name: str) -> None:
    cache = new_async_cache()

    with pytest.raises(InvalidOptionsError, match="starts the key of each value"):
        cache.values(name, str, ttl=60)


# A backend that fails


async def test_with_a_fallback_get_and_set_go_on_while_the_backend_fails() -> None:
    backend = AsyncFailingMemoryBackend()
    flags = AsyncCache(backend, fallback=Fallback(AsyncMemoryBackend())).values("flags", str, ttl=60)
    backend.down = True

    await flags.set("banner", "on")
    await flags.set_many({"promo": "off"})

    assert await flags.get("banner") == "on"
    assert await flags.get_many(["banner", "promo"]) == {"banner": "on", "promo": "off"}


async def test_without_a_fallback_get_and_set_raise_while_the_backend_fails() -> None:
    backend = AsyncFailingMemoryBackend()
    flags = AsyncCache(backend).values("flags", str, ttl=60)
    backend.down = True

    with pytest.raises(BackendError):
        await flags.set("banner", "on")
    with pytest.raises(BackendError):
        await flags.get("banner")


async def test_set_raises_while_the_backend_fails_and_the_fallback_keeps_nothing() -> None:
    backend, fallback = AsyncFailingMemoryBackend(), AsyncFailingMemoryBackend()
    flags = AsyncCache(backend, fallback=Fallback(fallback)).values("flags", str, ttl=60)
    backend.down = fallback.down = True

    with pytest.raises(BackendError):
        await flags.set("banner", "on")
    with pytest.raises(BackendError):
        await flags.set_many({"promo": "off"})


async def test_add_raises_while_the_backend_fails_even_with_a_fallback() -> None:
    backend = AsyncFailingMemoryBackend()
    jobs = AsyncCache(backend, fallback=Fallback(AsyncMemoryBackend())).values("jobs", str, ttl=60)
    backend.down = True

    with pytest.raises(BackendError):
        await jobs.add("export", "worker 1")


async def test_get_tells_a_stored_none_from_a_miss_by_its_default(new_async_cache: NewAsyncCache) -> None:
    missing = object()
    values: Any = new_async_cache().values("maybe", int | None, ttl=60)  # type: ignore[arg-type]  # a union the codec reads, which type[R] cannot name
    await values.set("none", None)

    stored = await values.get("none", missing)
    miss = await values.get("other", missing)

    assert (stored, miss) == (None, missing)


def _load(source: Source, user_id: int) -> Callable[[], Awaitable[User]]:
    """A function of no arguments that asks source for user_id."""

    async def load() -> User:
        return source(user_id)

    return load
