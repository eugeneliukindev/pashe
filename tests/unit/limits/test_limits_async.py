"""Rate limits: a fixed window, a sliding window and a token bucket let calls through up to their limit and refuse the rest.

Over a backend that fails or changes under them, the call is refused or fails, and the hooks hear of it.
"""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING, override

import pytest

from pashe import AsyncRateLimiter
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.errors import BackendError, InvalidOptionsError, OneProcessWarning, RateLimitedError
from pashe.hooks import Operation
from pashe.limits import FixedWindow, SlidingWindow, TokenBucket
from tests.harness.helpers import NewAsyncLimiter, RecordingHook

if TYPE_CHECKING:
    from pashe.limits import Limit
    from tests.harness.helpers import Clock


async def test_a_fixed_window_refuses_calls_over_it_for_its_ban(new_async_limiter: NewAsyncLimiter) -> None:
    limiter = new_async_limiter()
    limit = FixedWindow(calls=2, per=60, ban_for=120)
    await limiter.count(limit, "api")
    await limiter.count(limit, "api")

    with pytest.raises(RateLimitedError) as refused:
        await limiter.count(limit, "api")

    assert refused.value.retry_after_seconds == 120


async def test_a_sliding_window_refuses_calls_over_it(clock: Clock, new_async_limiter: NewAsyncLimiter) -> None:
    clock.now = 1000.0
    limiter = new_async_limiter(clock=clock)
    for _ in range(3):
        await limiter.count(SlidingWindow.per_second(3), "api")

    with pytest.raises(RateLimitedError) as refused:
        await limiter.count(SlidingWindow.per_second(3), "api")

    assert 0 < refused.value.retry_after_seconds <= 2


async def test_a_sliding_window_lets_calls_through_once_it_passed(
    clock: Clock, new_async_limiter: NewAsyncLimiter
) -> None:
    clock.now = 1000.0
    limiter = new_async_limiter(clock=clock)
    for _ in range(3):
        await limiter.count(SlidingWindow.per_second(3), "api")

    clock.now += 2
    state = await limiter.count(SlidingWindow.per_second(3), "api")

    assert state is not None
    assert state.remaining == 2


async def test_a_token_bucket_lets_a_burst_through_and_refuses_past_it(
    clock: Clock, new_async_limiter: NewAsyncLimiter
) -> None:
    limiter = new_async_limiter(clock=clock)
    bucket = TokenBucket(calls=1, per=10, burst=3)
    passed = [await limiter.count(bucket, "api") for _ in range(3)]

    with pytest.raises(RateLimitedError) as refused:
        await limiter.count(bucket, "api")

    assert [state.remaining for state in passed if state is not None] == [2, 1, 0]
    assert refused.value.retry_after_seconds == pytest.approx(10)


async def test_a_token_bucket_gains_a_token_back_at_its_pace(clock: Clock, new_async_limiter: NewAsyncLimiter) -> None:
    first_limiter, second_limiter = new_async_limiter(clock=clock), new_async_limiter(clock=clock)
    bucket = TokenBucket(calls=1, per=10, burst=2)
    await first_limiter.count(bucket, "api")
    await second_limiter.count(bucket, "api")
    with pytest.raises(RateLimitedError):
        await first_limiter.count(bucket, "api")
    clock.now += 10

    state = await second_limiter.count(bucket, "api")

    assert state is not None
    assert state.remaining == 0
    assert state.reset_after_seconds == pytest.approx(20)


async def test_limits_on_one_key_count_apart(clock: Clock, new_async_limiter: NewAsyncLimiter) -> None:
    # at the start of a window, so the last one does not weigh
    clock.now = 1_000_000.0
    limiter = new_async_limiter(clock=clock)
    for _ in range(3):
        await limiter.count(SlidingWindow(calls=100, per=60), "ip:1")
        await limiter.count(FixedWindow(calls=100, per=60), "user:1")

    sliding = await limiter.count(SlidingWindow(calls=5, per=60), "ip:1")
    fixed = await limiter.count(FixedWindow(calls=3, per=3600), "user:1")

    assert sliding is not None
    assert fixed is not None
    assert (sliding.remaining, fixed.remaining) == (4, 2)


async def test_the_state_of_a_sliding_window(clock: Clock, new_async_limiter: NewAsyncLimiter) -> None:
    # at the start of a window, so the last one does not weigh
    clock.now = 1_000_000.0
    limiter = new_async_limiter(clock=clock)

    first = await limiter.count(SlidingWindow.per_second(3), "api")
    second = await limiter.count(SlidingWindow.per_second(3), "api", cost=2)

    assert first is not None
    assert second is not None
    assert (first.calls, first.remaining) == (3, 2)
    assert second.remaining == 0
    assert 0 < second.reset_after_seconds <= 1


async def test_the_state_of_a_fixed_window(new_async_limiter: NewAsyncLimiter) -> None:
    limiter = new_async_limiter()

    state = await limiter.count(FixedWindow(calls=5, per=60), "login", cost=3)

    assert state is not None
    assert state.remaining == 2
    assert 59 < state.reset_after_seconds <= 60


async def test_a_cost_over_the_limit_is_refused(new_async_limiter: NewAsyncLimiter) -> None:
    limiter = new_async_limiter()

    with pytest.raises(InvalidOptionsError):
        await limiter.count(SlidingWindow.per_second(3), "api", cost=4)


@pytest.mark.parametrize(
    "limit",
    [
        pytest.param(SlidingWindow.per_minute(5), id="sliding-window"),
        pytest.param(FixedWindow(calls=5, per=60), id="fixed-window"),
        pytest.param(TokenBucket.per_minute(5), id="token-bucket"),
    ],
)
async def test_peek_counts_nothing_and_reset_forgets_every_call(
    clock: Clock, limit: Limit, new_async_limiter: NewAsyncLimiter
) -> None:
    limiter = new_async_limiter(clock=clock)
    for _ in range(5):
        await limiter.count(limit, "user:1")

    peeked = [(await limiter.peek(limit, "user:1")).remaining for _ in range(2)]
    await limiter.reset(limit, "user:1")
    after = await limiter.count(limit, "user:1")

    assert peeked == [0, 0]
    assert after is not None
    assert after.remaining == 4


async def test_a_token_bucket_that_changes_under_every_try_fails_the_call() -> None:
    class Contended(AsyncMemoryBackend):
        @override
        async def set_if_equals(
            self,
            key: str,
            value: bytes,
            new_value: bytes,
            /,
            *,
            ttl: float | None = None,
        ) -> bool:
            return False

    with warnings.catch_warnings(action="ignore", category=OneProcessWarning):
        limiter = AsyncRateLimiter(Contended())
    bucket = TokenBucket.per_minute(5)
    await limiter.count(bucket, "api")

    open_state = await limiter.count(bucket, "api")

    assert open_state is None
    with pytest.raises(BackendError, match="changed under each"):
        await limiter.count(bucket, "api", fail_open=False)


async def test_a_call_over_the_limit_is_refused_when_taking_back_its_count_fails() -> None:
    hook = RecordingHook()
    limiter = AsyncRateLimiter(_UndoFails(), hooks=[hook])
    limit = SlidingWindow(calls=1, per=60)
    await limiter.count(limit, "api")

    with pytest.raises(RateLimitedError):
        await limiter.count(limit, "api")

    assert [(event.operation, type(event.error)) for event in hook.errors] == [
        (Operation.RATE_LIMIT_REFUSAL, BackendError)
    ]


async def test_a_call_over_a_fixed_window_is_refused_when_starting_its_ban_fails() -> None:
    hook = RecordingHook()
    limiter = AsyncRateLimiter(_BanFails(), hooks=[hook])
    limit = FixedWindow(calls=1, per=60, ban_for=600)
    await limiter.count(limit, "api", fail_open=True)

    with pytest.raises(RateLimitedError):
        await limiter.count(limit, "api", fail_open=True)

    assert [(event.operation, type(event.error)) for event in hook.errors] == [
        (Operation.RATE_LIMIT_REFUSAL, BackendError)
    ]


async def test_a_hook_of_on_call_and_on_error_alone_hears_rate_limits_and_near_reads() -> None:
    hook = RecordingHook()
    limiter = AsyncRateLimiter(
        AsyncNearCacheBackend(AsyncMemoryBackend(), AsyncMemoryBackend(), hooks=[hook]),
        hooks=[hook],
    )

    state = await limiter.count(FixedWindow(calls=2, per=60, ban_for=60), "ip")

    assert state is not None
    assert state.remaining == 1
    assert hook.errors == []


class _UndoFails(AsyncMemoryBackend):
    # the backend fails to take back the count of a refused call
    __slots__ = ()

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        if by < 0:
            msg = "the backend is down"
            raise BackendError(msg)
        return await super().incr(key, by, ttl=ttl)


class _BanFails(AsyncMemoryBackend):
    # the backend fails to start the ban of a fixed window
    __slots__ = ()

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        msg = "the backend is down"
        raise BackendError(msg)
