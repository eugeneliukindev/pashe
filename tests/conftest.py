from __future__ import annotations

import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import hypothesis
import pytest

from pashe import AsyncCache, AsyncLocks, AsyncRateLimiter, Cache, Locks, RateLimiter
from pashe._internal.backends.keyspace_async import AsyncKeyspaceBackend
from pashe._internal.backends.keyspace_sync import KeyspaceBackend
from tests.harness import stores_async, stores_sync
from tests.harness.helpers import Clock
from tests.harness.stores import SERVED, STORE_PARAMS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from pashe.backends import AsyncBackend, Backend
    from tests.harness.helpers import (
        NewAsyncBackend,
        NewAsyncCache,
        NewAsyncLimiter,
        NewAsyncLocks,
        NewBackend,
        NewCache,
        NewLimiter,
        NewLocks,
    )

# A memory backend stands for the shared server in most tests, as testing.md shows users, so
# OneProcessWarning is let by; the tests of it catch it with pytest.warns. A mark, not an entry of
# filterwarnings in pyproject.toml: that one imports pashe before coverage starts.
# no deadline: under the load of every worker of xdist an example of a property may take longer than one alone does
hypothesis.settings.register_profile("pashe", deadline=None)
hypothesis.settings.load_profile("pashe")

_ONE_PROCESS = pytest.mark.filterwarnings("ignore::pashe.errors.OneProcessWarning")
_SERVERS: Final = ("redis", "cluster", "memcached", "postgres", "nats")
_TESTS: Final = Path(__file__).parent
_LEVELS: Final = ("unit", "contract", "integration", "stress", "docs")


# first: -m deselects by the marks this adds
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        item.add_marker(_ONE_PROCESS)
        # the folder is the level of a test: -m unit runs what needs no I/O
        level = item.path.relative_to(_TESTS).parts[0]
        if level in _LEVELS:
            item.add_marker(getattr(pytest.mark, level))
        if any(item.get_closest_marker(server) for server in _SERVERS):
            item.add_marker(pytest.mark.server)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def key_prefix() -> str:
    """A prefix of keys of this test alone: a cluster has one database, which test processes share."""
    return f"{uuid.uuid4().hex}:"


@pytest.fixture(params=STORE_PARAMS)
def store(request: pytest.FixtureRequest) -> str:
    """The store a test runs over: every kind of it here; the unit tests take memory alone."""
    return str(request.param)


@pytest.fixture
async def new_async_backend(
    request: pytest.FixtureRequest,
    key_prefix: str,
    store: str,
) -> AsyncIterator[NewAsyncBackend]:
    """Make async backends of the store of the test, each as a process of its own; each is closed after the test."""
    connect = stores_async.STORES[store](request)
    made: list[AsyncBackend] = []

    def make() -> AsyncBackend:
        backend = connect()
        made.append(backend)
        # The tests of a process share its servers, and a cluster has one database: each test keeps its
        # keys under a prefix of its own, which still spreads them over the slots, and so over the nodes.
        return AsyncKeyspaceBackend(backend, key_prefix, owner="the test") if store in SERVED else backend

    # a pool that opens in a test would leak from it
    await make().ping()

    yield make

    # a store of memory gives one backend to every process
    for backend in dict.fromkeys(made):
        await backend.close()


@pytest.fixture
async def new_async_cache(new_async_backend: NewAsyncBackend) -> AsyncIterator[NewAsyncCache]:
    """Make async caches over the store of the test, each as a process of its own."""
    made: list[AsyncCache] = []

    def make(**options: Any) -> AsyncCache:
        cache = AsyncCache(new_async_backend(), **options)
        made.append(cache)
        return cache

    yield make

    # its background tasks stop
    for cache in made:
        await cache.close()


@pytest.fixture
def new_async_locks(new_async_backend: NewAsyncBackend) -> NewAsyncLocks:
    """Make async locks over the store of the test, each as a process of its own."""
    return lambda **options: AsyncLocks(new_async_backend(), **options)  # pyright: ignore[reportUnknownVariableType]


@pytest.fixture
def new_async_limiter(new_async_backend: NewAsyncBackend) -> NewAsyncLimiter:
    """Make async rate limiters over the store of the test, each as a process of its own."""
    return lambda **options: AsyncRateLimiter(new_async_backend(), **options)  # pyright: ignore[reportUnknownVariableType]


@pytest.fixture
def new_backend(
    request: pytest.FixtureRequest,
    key_prefix: str,
    store: str,
) -> Iterator[NewBackend]:
    """Make backends of the store of the test, as new_async_backend."""
    connect = stores_sync.STORES[store](request)
    made: list[Backend] = []

    def make() -> Backend:
        backend = connect()
        made.append(backend)
        return KeyspaceBackend(backend, key_prefix, owner="the test") if store in SERVED else backend

    make().ping()

    yield make

    for backend in dict.fromkeys(made):
        backend.close()


@pytest.fixture
def new_cache(new_backend: NewBackend) -> Iterator[NewCache]:
    """Make caches over the store of the test, each as a process of its own."""
    made: list[Cache] = []

    def make(**options: Any) -> Cache:
        cache = Cache(new_backend(), **options)
        made.append(cache)
        return cache

    yield make

    for cache in made:
        cache.close()


@pytest.fixture
def new_locks(new_backend: NewBackend) -> NewLocks:
    """Make locks over the store of the test, each as a process of its own."""
    return lambda **options: Locks(new_backend(), **options)  # pyright: ignore[reportUnknownVariableType]


@pytest.fixture
def new_limiter(new_backend: NewBackend) -> NewLimiter:
    """Make rate limiters over the store of the test, each as a process of its own."""
    return lambda **options: RateLimiter(new_backend(), **options)  # pyright: ignore[reportUnknownVariableType]
