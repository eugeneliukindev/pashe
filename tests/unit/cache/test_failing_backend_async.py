"""A cached function over a failing backend: it loads, reports the failure, and answers from the fallback."""

from __future__ import annotations

import logging

import pytest

import pashe
from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError
from pashe.hooks import CacheStatus, LoggingHook, Operation
from pashe.options import Fallback, Stale
from tests.harness.helpers import AsyncFailingMemoryBackend, Clock, RecordingHook, Source


async def test_the_logging_hook_logs_what_a_failing_backend_worked_around(caplog: pytest.LogCaptureFixture) -> None:
    backend = AsyncFailingMemoryBackend()
    cache = AsyncCache(backend, hooks=[LoggingHook()])
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    backend.down = True

    with caplog.at_level(logging.WARNING, logger="pashe"):
        await get_user(1)

    (record,) = caplog.records
    assert record.message == "pashe: get 'user:1': the backend is down"
    assert (record.pashe_operation, record.pashe_key) == ("get", "user:1")  # type: ignore[attr-defined]  # extra
    assert record.exc_info is not None


async def test_a_failing_backend_loads_and_reports() -> None:
    hook = RecordingHook()
    backend = AsyncFailingMemoryBackend()
    cache = AsyncCache(backend, hooks=[hook])
    source = Source()

    @cache(ttl=60, key="user:{user_id}")
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    backend.down = True

    users = [await get_user(1), await get_user(1)]

    assert users == [{"id": 1, "version": 1}] * 2
    assert source.calls == 2
    assert all(isinstance(event.error, BackendError) for event in hook.errors)
    assert (hook.errors[0].operation, hook.errors[0].key) == (Operation.GET, "user:1")


async def test_the_fallback_answers_while_the_backend_fails() -> None:
    hook = RecordingHook()
    backend = AsyncFailingMemoryBackend()
    cache = AsyncCache(backend, hooks=[hook], fallback=Fallback(AsyncMemoryBackend()))
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    backend.down = True

    await get_user(1)
    user = await get_user(1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 1
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.FALLBACK]


async def test_a_load_of_no_cache_over_a_failing_backend_answers_from_the_fallback_after_it() -> None:
    hook = RecordingHook()
    backend = AsyncFailingMemoryBackend()
    cache = AsyncCache(backend, hooks=[hook], fallback=Fallback(AsyncMemoryBackend()))
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    backend.down = True
    with pashe.no_cache():
        await get_user(1)

    user = await get_user(1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 1
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.FALLBACK]


async def test_an_entry_of_the_fallback_past_its_windows_is_a_miss(clock: Clock) -> None:
    backend = AsyncFailingMemoryBackend()
    cache = AsyncCache(backend, fallback=Fallback(AsyncMemoryBackend(), ttl=600), clock=clock)
    source = Source()

    @cache(ttl=0, stale=Stale(if_error=30))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    backend.down = True
    await get_user(1)
    clock.now += 31

    await get_user(1)

    assert source.calls == 2


@pytest.mark.parametrize(
    ("elapsed", "loads"),
    [
        pytest.param(9, 1, id="within-the-ttl-answers-from-the-fallback"),
        pytest.param(11, 2, id="after-the-ttl-loads-again"),
    ],
)
async def test_a_result_stays_in_the_fallback_for_its_ttl(
    clock: Clock,
    elapsed: float,
    loads: int,
) -> None:
    backend = AsyncFailingMemoryBackend()
    kept = AsyncMemoryBackend(clock=clock)
    cache = AsyncCache(backend, clock=clock, fallback=Fallback(kept, ttl=10))
    source = Source()

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    backend.down = True
    await get_user(1)

    clock.now += elapsed
    await get_user(1)

    assert source.calls == loads
