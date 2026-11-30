from __future__ import annotations

import asyncio
import itertools
import uuid
from typing import TYPE_CHECKING, Final, TypedDict

import pytest
from tests.harness.helpers import ASYNC, SYNC, RecordingHook
from tests.harness.stores import STORE_PARAMS, STORES

from pashe import AsyncCache, Cache

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pytest_benchmark.fixture import BenchmarkFixture

    from pashe.hooks import Outcome

_ITEMS: Final = 100  # of a batch
_ASYNC_CALLS: Final = 100  # in one run of the loop, so entering it is not what is measured


class User(TypedDict):
    id: int
    name: str


@pytest.fixture(params=STORE_PARAMS)
def cache(request: pytest.FixtureRequest) -> Iterator[Cache]:
    """A cache over each store the tests run over, as a service of one process would run it."""
    connect = STORES[request.param](request, SYNC)
    opened = SYNC.new_cache(connect(), prefix=f"{uuid.uuid4().hex}:")
    assert isinstance(opened, Cache)
    yield opened
    opened.close()


@pytest.fixture
def loop() -> Iterator[asyncio.Runner]:
    with asyncio.Runner() as runner:
        yield runner


@pytest.fixture(params=STORE_PARAMS)
def async_cache(request: pytest.FixtureRequest, loop: asyncio.Runner) -> Iterator[AsyncCache]:
    """As cache, of the async side, in loop."""
    connect = STORES[request.param](request, ASYNC)

    async def open_cache() -> AsyncCache:
        opened = ASYNC.new_cache(connect(), prefix=f"{uuid.uuid4().hex}:")
        assert isinstance(opened, AsyncCache)
        return opened

    opened = loop.run(open_cache())
    yield opened
    loop.run(opened.aclose())


def test_a_hit(cache: Cache, benchmark: BenchmarkFixture) -> None:
    @cache(ttl=300)
    def get_user(user_id: int) -> User:
        return User(id=user_id, name="Ann")

    get_user(1)
    benchmark.group = "caches: a call answered from the cache"

    answered = benchmark(get_user, 1)

    assert answered == User(id=1, name="Ann")


def test_a_miss(cache: Cache, benchmark: BenchmarkFixture) -> None:
    @cache(ttl=300)
    def get_user(user_id: int) -> User:
        return User(id=user_id, name="Ann")

    users = itertools.count()
    benchmark.group = "caches: a call that loads and stores"

    answered = benchmark(lambda: get_user(next(users)))

    assert answered["name"] == "Ann"


def test_async_hits(async_cache: AsyncCache, loop: asyncio.Runner, benchmark: BenchmarkFixture) -> None:
    @async_cache(ttl=300)
    async def get_user(user_id: int) -> User:
        return User(id=user_id, name="Ann")

    async def calls() -> User:
        return [await get_user(1) for _ in range(_ASYNC_CALLS)][-1]

    loop.run(calls())
    benchmark.group = f"caches: {_ASYNC_CALLS} async calls answered from the cache"

    answered = benchmark(lambda: loop.run(calls()))

    assert answered == User(id=1, name="Ann")


def test_async_misses(async_cache: AsyncCache, loop: asyncio.Runner, benchmark: BenchmarkFixture) -> None:
    @async_cache(ttl=300)
    async def get_user(user_id: int) -> User:
        return User(id=user_id, name="Ann")

    users = itertools.count()

    async def calls() -> User:
        return [await get_user(next(users)) for _ in range(_ASYNC_CALLS)][-1]

    benchmark.group = f"caches: {_ASYNC_CALLS} async calls that load and store"

    answered = benchmark(lambda: loop.run(calls()))

    assert answered["name"] == "Ann"


@pytest.fixture(params=STORE_PARAMS)
def hooked_cache(request: pytest.FixtureRequest) -> Iterator[Cache]:
    """A cache with a prefix and one hook, which takes the outcome of every call."""
    outcomes: list[Outcome] = []
    connect = STORES[request.param](request, SYNC)
    opened = SYNC.new_cache(connect(), prefix=f"{uuid.uuid4().hex}:", hooks=[RecordingHook(outcomes=outcomes)])
    assert isinstance(opened, Cache)
    yield opened
    opened.close()


def test_a_hit_with_tags_and_a_hook(hooked_cache: Cache, benchmark: BenchmarkFixture) -> None:
    @hooked_cache(ttl=300, key="user:{user_id}", tags=["users", "user:{user_id}"])
    def get_user(user_id: int) -> User:
        return User(id=user_id, name="Ann")

    get_user(1)
    benchmark.group = "caches: a call with 2 tags and a hook, answered from the cache"

    answered = benchmark(get_user, 1)

    assert answered == User(id=1, name="Ann")


def test_a_batch_of_hits(cache: Cache, benchmark: BenchmarkFixture) -> None:
    @cache.batch(ttl=300)
    def get_users(user_ids: list[int]) -> dict[int, User]:
        return {user_id: User(id=user_id, name="Ann") for user_id in user_ids}

    asked = list(range(_ITEMS))
    get_users(asked)
    benchmark.group = f"caches: a batch of {_ITEMS} items answered from the cache"

    answered = benchmark(get_users, asked)

    assert list(answered) == asked


def test_a_batch_of_misses(cache: Cache, benchmark: BenchmarkFixture) -> None:
    @cache.batch(ttl=300)
    def get_users(user_ids: list[int]) -> dict[int, User]:
        return {user_id: User(id=user_id, name="Ann") for user_id in user_ids}

    starts = itertools.count(step=_ITEMS)
    benchmark.group = f"caches: a batch of {_ITEMS} items loaded and stored"

    answered = benchmark(lambda: get_users(range(start := next(starts), start + _ITEMS)))

    assert len(answered) == _ITEMS


def test_a_value_is_read(cache: Cache, benchmark: BenchmarkFixture) -> None:
    users = cache.values("users", User, ttl=300)
    users.set("1", User(id=1, name="Ann"))
    benchmark.group = "caches: get of values"

    read = benchmark(users.get, "1")

    assert read == User(id=1, name="Ann")


def test_a_value_is_set(cache: Cache, benchmark: BenchmarkFixture) -> None:
    users = cache.values("users", User, ttl=300)
    benchmark.group = "caches: set of values"

    benchmark(users.set, "1", User(id=1, name="Ann"))

    assert users.get("1") == User(id=1, name="Ann")
