"""limited: every call counts against the limit of its key, at the cost the decorator gives, and fails open or closed while the backend is down."""

from __future__ import annotations

import contextlib

import pytest

from pashe import AsyncRateLimiter
from pashe.errors import BackendError, InvalidOptionsError, RateLimitedError
from pashe.limits import FixedWindow
from tests.harness.helpers import AsyncFailingMemoryBackend, NewAsyncLimiter


async def test_rate_limited_counts_calls_per_key(new_async_limiter: NewAsyncLimiter) -> None:
    limiter = new_async_limiter()

    @limiter.limited(FixedWindow(calls=2, per=60), key="api:{user_id}")
    async def call_api(user_id: int) -> int:
        return user_id

    assert [await call_api(1), await call_api(1)] == [1, 1]
    with pytest.raises(RateLimitedError):
        await call_api(1)
    assert await call_api(2) == 2


async def test_every_call_of_a_rate_limited_function_costs_what_the_decorator_says(
    new_async_limiter: NewAsyncLimiter,
) -> None:
    limiter = new_async_limiter()

    @limiter.limited(FixedWindow(calls=5, per=60), cost=2)
    async def search() -> str:
        return "ok"

    passed = [await search(), await search()]

    assert passed == ["ok", "ok"]
    with pytest.raises(RateLimitedError):
        await search()


def test_a_cost_over_the_limit_is_refused_as_the_function_is_decorated(new_async_limiter: NewAsyncLimiter) -> None:
    limiter = new_async_limiter()

    with pytest.raises(InvalidOptionsError, match="cost"):
        limiter.limited(FixedWindow(calls=5, per=60), cost=6)


@pytest.mark.parametrize(
    "fail_open",
    [
        pytest.param(True, id="fails-open"),
        pytest.param(False, id="fails-closed"),
    ],
)
async def test_a_rate_limited_function_fails_open_or_closed(*, fail_open: bool) -> None:
    backend = AsyncFailingMemoryBackend()
    limiter = AsyncRateLimiter(backend)
    calls: list[str] = []

    @limiter.limited(FixedWindow(calls=5, per=60), fail_open=fail_open)
    async def login() -> None:
        calls.append("login")

    backend.down = True

    with contextlib.nullcontext() if fail_open else pytest.raises(BackendError):
        await login()

    assert calls == (["login"] if fail_open else [])
