from __future__ import annotations

import contextlib
import uuid
from typing import TYPE_CHECKING

import hypothesis
import pytest

from tests.harness.helpers import SIDES, Clock, call, close
from tests.harness.stores import SERVED, STORE_PARAMS, STORES

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterator, Callable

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
# no deadline: under the load of every worker of xdist an example of a property may take longer than one alone does
hypothesis.settings.register_profile("pashe", deadline=None)
hypothesis.settings.load_profile("pashe")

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
    async with _processes(request, side, key_prefix) as (backend, opened):

        def make(**options: object) -> EitherCache:
            cache = side.new_cache(backend(), **options)
            # a cache closes its backend
            opened.append(cache)
            return cache

        yield make


@pytest.fixture(params=STORE_PARAMS)
async def new_process_locks(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncIterator[NewLocks]:
    """Make the locks of the side over one store of every kind, each as a process of its own."""
    async with _processes(request, side, key_prefix) as (backend, opened):

        def make(**options: object) -> EitherLocks:
            given = backend()
            # locks do not close the backend they were given
            opened.append(given)
            return side.new_locks(given, **options)

        yield make


@pytest.fixture(params=STORE_PARAMS)
async def new_process_limiter(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncIterator[NewLimiter]:
    """Make rate limiters of the side over one store of every kind, each as a process of its own."""
    async with _processes(request, side, key_prefix) as (backend, opened):

        def make(**options: object) -> EitherLimiter:
            given = backend()
            # a rate limiter does not close the backend it was given
            opened.append(given)
            return side.new_limiter(given, **options)

        yield make


@contextlib.asynccontextmanager
async def _processes(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncGenerator[tuple[Callable[[], EitherBackend], list[EitherBackend | EitherCache]]]:
    """A backend of its own for each process a test makes, over the store of the param; what opened goes closed."""
    connect = STORES[request.param](request, side)
    first = connect()
    # a pool that opens in a test would leak from it
    await call(first.ping)
    opened: list[EitherBackend | EitherCache] = []

    def backend() -> EitherBackend:
        made = connect()
        return side.prefixed(made, key_prefix) if request.param in SERVED else made

    yield backend, opened

    for one in opened:
        await close(one)
    await close(first)
