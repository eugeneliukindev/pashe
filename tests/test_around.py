"""locked and rate_limited: every call of a function inside a lock or a limit."""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from typing import TYPE_CHECKING

import pytest

from pashe import AsyncLocks, AsyncRateLimiter, Locks, RateLimiter
from pashe.backends import AsyncBackend, AsyncMemoryBackend, MemoryBackend
from pashe.errors import BackendError, InvalidOptionsError, RateLimitedError
from pashe.ratelimit import FixedWindow
from tests.harness.helpers import call

if TYPE_CHECKING:
    from tests.harness.helpers import Side


def test_locked_runs_calls_of_one_key_one_at_a_time() -> None:
    locks = Locks(MemoryBackend())
    running = peak = 0
    guard = threading.Lock()

    @locks.locked(ttl=5, key="report:{report_id}")
    def build(report_id: int) -> int:
        nonlocal running, peak
        with guard:
            running += 1
            peak = max(peak, running)
        time.sleep(0.02)
        with guard:
            running -= 1
        return report_id

    threads = [threading.Thread(target=build, args=(1,)) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak == 1


async def test_async_locked_runs_calls_of_one_key_one_at_a_time() -> None:
    locks = AsyncLocks(AsyncMemoryBackend())
    order: list[str] = []

    @locks.locked(ttl=5)
    async def build(name: str) -> None:
        order.append(name)
        await asyncio.sleep(0.01)
        order.append(name)

    await asyncio.gather(build("a"), build("b"))
    assert order in (["a", "a", "b", "b"], ["b", "b", "a", "a"])


def test_rate_limited_counts_calls_per_key() -> None:
    limiter = RateLimiter(MemoryBackend())

    @limiter.limited(FixedWindow(calls=2, per=60), key="api:{user_id}")
    def call_api(user_id: int) -> int:
        return user_id

    assert [call_api(1), call_api(1)] == [1, 1]
    with pytest.raises(RateLimitedError):
        call_api(1)
    assert call_api(2) == 2


async def test_async_rate_limited() -> None:
    limiter = AsyncRateLimiter(AsyncMemoryBackend())

    @limiter.limited(FixedWindow(calls=1, per=60))
    async def call_api() -> str:
        return "ok"

    assert await call_api() == "ok"
    with pytest.raises(RateLimitedError):
        await call_api()


def test_every_call_of_a_rate_limited_function_costs_what_the_decorator_says() -> None:
    limiter = RateLimiter(MemoryBackend())

    @limiter.limited(FixedWindow(calls=5, per=60), cost=2)
    def search() -> str:
        return "ok"

    passed = [search(), search()]

    assert passed == ["ok", "ok"]
    with pytest.raises(RateLimitedError):
        search()


def test_a_cost_over_the_limit_is_refused_as_the_function_is_decorated() -> None:
    limiter = RateLimiter(MemoryBackend())

    with pytest.raises(InvalidOptionsError, match="cost"):
        limiter.limited(FixedWindow(calls=5, per=60), cost=6)


@pytest.mark.parametrize("fail_open", [True, False])
async def test_a_rate_limited_function_fails_open_or_closed(side: Side, *, fail_open: bool) -> None:
    backend = side.failing_memory()
    limiter = AsyncRateLimiter(backend) if isinstance(backend, AsyncBackend) else RateLimiter(backend)
    calls: list[str] = []

    def login() -> None:
        calls.append("login")

    limited = limiter.limited(FixedWindow(calls=5, per=60), fail_open=fail_open)(side.function(login))
    backend.down = True

    with contextlib.nullcontext() if fail_open else pytest.raises(BackendError):
        await call(limited)

    assert calls == (["login"] if fail_open else [])


def test_decorated_methods_keep_working() -> None:
    locks = Locks(MemoryBackend())

    class Reports:
        @locks.locked(ttl=5, key="report:{report_id}")
        def build(self, report_id: int) -> int:
            return report_id * 10

    assert Reports().build(4) == 40


def test_a_function_of_the_other_kind_is_refused() -> None:
    async def aload() -> None:
        return None

    def load() -> None:
        return None

    with pytest.raises(TypeError, match="AsyncLocks"):
        Locks(MemoryBackend()).locked(ttl=5)(aload)
    with pytest.raises(TypeError, match="Locks"):
        AsyncLocks(AsyncMemoryBackend()).locked(ttl=5)(load)  # type: ignore[arg-type]
