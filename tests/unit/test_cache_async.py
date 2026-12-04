"""The basic API of a cache: it answers a ping, shows what it is, and closes what it was given, even when one fails."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

import pytest

import pashe
from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError
from pashe.options import Fallback

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncCache


def test_version() -> None:
    assert pashe.__version__


async def test_ping(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    await cache.ping()


# What the objects show


def test_a_cache_shows_its_backend_and_prefix(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache(prefix="app:")

    shown = repr(cache)

    assert shown == f"{type(cache).__name__}({AsyncMemoryBackend.__name__}(entries=0, max_entries=1000), prefix='app:')"


def test_a_cached_function_shows_its_function(new_async_cache: NewAsyncCache) -> None:
    async def get_user(user_id: int) -> int:
        return user_id

    get_user_cached = new_async_cache()(ttl=60)(get_user)

    shown = repr(get_user_cached)

    assert shown == f"{type(get_user_cached).__name__}({get_user.__qualname__})"


def test_a_cached_batch_function_shows_its_function(new_async_cache: NewAsyncCache) -> None:
    async def get_users(user_ids: list[int]) -> dict[int, int]:
        return {user_id: user_id for user_id in user_ids}

    get_users_cached = new_async_cache().batch(ttl=60)(get_users)

    shown = repr(get_users_cached)

    assert shown == f"{type(get_users_cached).__name__}({get_users.__qualname__})"


# What a cache closes


async def test_a_cache_closes_what_it_was_given() -> None:
    backend, fallback = _RecordsClose(), _RecordsClose()

    async with AsyncCache(backend, fallback=Fallback(fallback)):
        pass

    assert backend.closed
    assert fallback.closed


async def test_closing_a_cache_closes_the_fallback_when_the_backend_fails_to_close() -> None:
    fallback = _RecordsClose()
    cache = AsyncCache(_CloseFails(), fallback=Fallback(fallback))

    with pytest.raises(BackendError):
        await cache.close()

    assert fallback.closed


class _CloseFails(AsyncMemoryBackend):
    __slots__ = ()

    @override
    async def close(self) -> None:
        msg = "the backend is down"
        raise BackendError(msg)


class _RecordsClose(AsyncMemoryBackend):
    __slots__ = ("closed",)

    def __init__(self) -> None:
        super().__init__()

        self.closed = False

    @override
    async def close(self) -> None:
        self.closed = True
        await super().close()
