from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import pytest

from tests.harness.helpers import SIDES, Clock, call, close
from tests.harness.stores import SERVED, STORE_PARAMS, STORES

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.harness.helpers import (
        EitherBackend,
        EitherCache,
        EitherLimiter,
        EitherLocks,
        NewCache,
        NewLimiter,
        NewLocks,
        Side,
    )

# A memory backend stands for the shared server in most tests, as testing.md shows users, so
# OneProcessWarning is let by; the tests of it catch it with pytest.warns. A mark, not an entry of
# filterwarnings in pyproject.toml: that one imports pashe before coverage starts.
_ONE_PROCESS = pytest.mark.filterwarnings("ignore::pashe.errors.OneProcessWarning")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        item.add_marker(_ONE_PROCESS)


@pytest.fixture(params=list(SIDES))
def side(request: pytest.FixtureRequest) -> Side:
    """Which side a test drives: Cache with def functions, or AsyncCache with async def functions.

    A test of one side alone narrows it by name: ``@pytest.mark.parametrize("side", ["async"], indirect=True)``.
    """
    return SIDES[request.param]


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def key_prefix() -> str:
    """A prefix of keys of this test alone: a cluster has one database, which test processes share."""
    return f"{uuid.uuid4().hex}:"


@pytest.fixture(params=STORE_PARAMS)
async def new_process_cache(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncIterator[NewCache]:
    """Make caches of the side over one store of every kind, each as a process of its own."""
    connect = STORES[request.param](request, side)
    first = connect()
    # a pool that opens in a test would leak from it
    await call(first.ping)
    caches: list[EitherCache] = []

    def make(**options: object) -> EitherCache:
        backend = connect()
        if request.param in SERVED:
            backend = side.prefixed(backend, key_prefix)
        cache = side.new_cache(backend, **options)
        caches.append(cache)
        return cache

    yield make

    for cache in caches:
        await close(cache)
    await close(first)


@pytest.fixture(params=STORE_PARAMS)
async def new_process_locks(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncIterator[NewLocks]:
    """Make the locks of the side over one store of every kind, each as a process of its own."""
    connect = STORES[request.param](request, side)
    first = connect()
    # a pool that opens in a test would leak from it
    await call(first.ping)
    backends: list[EitherBackend] = []

    def make(**options: object) -> EitherLocks:
        backend = connect()
        backends.append(backend)
        if request.param in SERVED:
            backend = side.prefixed(backend, key_prefix)
        return side.new_locks(backend, **options)

    yield make

    for backend in backends:
        await close(backend)
    await close(first)


@pytest.fixture(params=STORE_PARAMS)
async def new_process_limiter(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncIterator[NewLimiter]:
    """Make rate limiters of the side over one store of every kind, each as a process of its own."""
    connect = STORES[request.param](request, side)
    first = connect()
    # a pool that opens in a test would leak from it
    await call(first.ping)
    backends: list[EitherBackend] = []

    def make(**options: object) -> EitherLimiter:
        backend = connect()
        backends.append(backend)
        if request.param in SERVED:
            backend = side.prefixed(backend, key_prefix)
        return side.new_limiter(backend, **options)

    yield make

    for backend in backends:
        await close(backend)
    await close(first)
