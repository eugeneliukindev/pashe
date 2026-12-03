"""The basic API, locks and rate limits of a cache, on both sides."""

from __future__ import annotations

import asyncio
import time
import warnings
from typing import TYPE_CHECKING, override

import pytest

import pashe
from pashe import AsyncLocks, Cache, Locks, RateLimiter
from pashe.backends import AsyncMemoryBackend, MemoryBackend, NearCacheBackend
from pashe.errors import (
    BackendError,
    InvalidOptionsError,
    LockLoss,
    LockLostError,
    LockTimeoutError,
    OneProcessWarning,
    RateLimitedError,
)
from pashe.hooks import Operation
from pashe.limits import FixedWindow, Limit, SlidingWindow, TokenBucket
from pashe.locks import Lock
from pashe.options import Fallback
from tests.harness.helpers import LOOP_BLOCK_SECONDS, RecordingHook, call, run_block

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import Clock, NewCache, NewLimiter, NewLocks, Side


def test_version() -> None:
    assert pashe.__version__


async def test_ping(new_process_cache: NewCache) -> None:
    cache = new_process_cache()

    await call(cache.ping)


def test_a_cache_closes_what_it_was_given() -> None:
    backend, fallback = _RecordsClose(), _RecordsClose()

    with Cache(backend, fallback=Fallback(fallback)):
        pass

    assert backend.closed
    assert fallback.closed


# What the objects show


def test_a_cache_shows_its_backend_and_prefix(side: Side) -> None:
    cache = side.new_cache(prefix="app:")

    shown = repr(cache)

    assert shown == f"{type(cache).__name__}({side.memory.__name__}(entries=0, max_entries=1000), prefix='app:')"


def test_a_cached_function_shows_its_function(side: Side) -> None:
    def get_user(user_id: int) -> int:
        return user_id

    get_user_cached = side.new_cache()(ttl=60)(side.function(get_user))

    shown = repr(get_user_cached)

    assert shown == f"{type(get_user_cached).__name__}({get_user.__qualname__})"


def test_a_cached_batch_function_shows_its_function(side: Side) -> None:
    def get_users(user_ids: list[int]) -> dict[int, int]:
        return {user_id: user_id for user_id in user_ids}

    get_users_cached = side.new_cache().batch(ttl=60)(side.function(get_users))

    shown = repr(get_users_cached)

    assert shown == f"{type(get_users_cached).__name__}({get_users.__qualname__})"


def test_a_lock_shows_its_key_and_options(side: Side) -> None:
    lock = side.new_locks().lock("report", ttl=30, max_holders=2)

    shown = repr(lock)

    assert shown == f"{type(lock).__name__}('report', ttl=30.0, timeout=None, max_holders=2)"


# Locks


async def test_try_lock_takes_a_free_lock(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()

    lock = await call(locks.try_lock, "job", ttl=10)

    assert lock is not None


async def test_try_lock_of_a_held_lock_answers_none(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    await call(locks.try_lock, "job", ttl=10)

    lock = await call(locks.try_lock, "job", ttl=10)

    assert lock is None


async def test_the_block_of_a_lock_releases_it(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    lock = await call(locks.try_lock, "job", ttl=10)
    assert lock is not None

    await run_block(lock)

    assert await call(locks.try_lock, "job", ttl=10) is not None


@pytest.mark.parametrize("side", ["sync"], indirect=True)
def test_a_lock_is_held_while_its_block_runs(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    assert isinstance(locks, Locks)

    with locks.lock("job", ttl=1) as lease:
        held = locks.try_lock("job", ttl=1)

    assert lease.key == "job"
    assert held is None
    assert locks.try_lock("job", ttl=1) is not None


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_async_locks_of_one_key_run_one_at_a_time(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    assert isinstance(locks, AsyncLocks)
    order: list[str] = []

    async def worker(name: str) -> None:
        async with locks.lock("job", ttl=1):
            order.append(name)
            await asyncio.sleep(0.02)
            order.append(name)

    await asyncio.gather(worker("a"), worker("b"))

    assert order in (["a", "a", "b", "b"], ["b", "b", "a", "a"])


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_a_task_cancelled_as_its_lock_block_ends_still_releases_the_lock(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    assert isinstance(locks, AsyncLocks)

    async def worker() -> None:
        async with locks.lock("job", ttl=30):
            # lands while the exit waits for the extender
            asyncio.get_running_loop().call_soon(task.cancel)

    task = asyncio.create_task(worker())
    with pytest.raises(asyncio.CancelledError):
        await task

    assert await locks.try_lock("job", ttl=30) is not None


async def test_a_lock_entered_inside_its_own_block_is_refused(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()

    if isinstance(locks, Locks):
        lock = locks.lock("job", ttl=30)
        with lock:
            with pytest.raises(RuntimeError, match="inside its own block"):
                lock.__enter__()
            held = locks.try_lock("job", ttl=30) is None
    else:
        async_lock = locks.lock("job", ttl=30)
        async with async_lock:
            with pytest.raises(RuntimeError, match="inside its own block"):
                await async_lock.__aenter__()
            held = await locks.try_lock("job", ttl=30) is None

    assert held


async def test_a_lock_that_stays_busy_raises_after_its_timeout(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    await call(locks.try_lock, "job", ttl=5)
    lock = locks.lock("job", ttl=5, timeout=0.05)
    enter = lock.__enter__ if isinstance(lock, Lock) else lock.__aenter__

    with pytest.raises(LockTimeoutError):
        await call(enter)


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda locks: locks.lock("job", ttl=0), "ttl is 0"),
        (lambda locks: locks.lock("job", ttl=30, timeout=-1), "timeout is -1"),
        (lambda locks: locks.locked(ttl=30, timeout=-1), "timeout is -1"),
    ],
    ids=["ttl", "timeout", "locked"],
)
def test_lock_options_that_cannot_work_are_refused_before_the_lock_is_taken(
    make: Callable[[Locks], object], message: str
) -> None:
    locks = Locks(MemoryBackend())

    with pytest.raises(InvalidOptionsError, match=message):
        make(locks)


def test_a_lock_lost_is_raised_after_the_block() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=0.06)
    lock.__enter__()

    backend.failure = BackendError("the backend is down")
    time.sleep(0.1)

    with pytest.raises(LockLostError) as raised:
        lock.__exit__(None, None, None)

    assert raised.value.reason is LockLoss.NOT_EXTENDED
    assert isinstance(raised.value.__cause__, BackendError)


def test_one_failed_extension_keeps_the_lock() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=1)  # room for a slow runner to extend it after the blip
    lock.__enter__()

    backend.failure, backend.once = BackendError("a blip"), True
    time.sleep(1.2)

    lock.__exit__(None, None, None)
    assert backend.raised == 1


async def test_one_failed_async_extension_keeps_the_lock_and_the_block() -> None:
    backend = _AsyncExtensionsFail()
    finished = False

    async with AsyncLocks(backend).lock("job", ttl=1):  # as above
        backend.failure, backend.once = BackendError("a blip"), True
        await asyncio.sleep(1.2)
        finished = True

    assert finished
    assert backend.raised == 1


async def test_an_async_lock_lost_cancels_the_block_and_is_raised() -> None:
    backend = _AsyncExtensionsFail()
    finished = False

    async def hold() -> None:
        nonlocal finished
        async with AsyncLocks(backend).lock("job", ttl=0.06):
            backend.failure = BackendError("the backend is down")
            await asyncio.sleep(1)
            finished = True

    with pytest.raises(LockLostError) as raised:
        await hold()

    assert not finished
    assert raised.value.reason is LockLoss.NOT_EXTENDED


def test_a_lock_the_backend_no_longer_has_is_lost_as_expired() -> None:
    class Forgets(MemoryBackend):
        @override
        def expire_if_equals(
            self,
            key: str,
            value: bytes,
            ttl: float,
            /,
        ) -> bool:
            return False

    lock = Locks(Forgets()).lock("job", ttl=0.06)
    lock.__enter__()

    time.sleep(0.1)

    with pytest.raises(LockLostError) as raised:
        lock.__exit__(None, None, None)

    assert raised.value.reason is LockLoss.EXPIRED


async def test_an_async_lock_the_backend_no_longer_has_is_lost_as_expired() -> None:
    class Forgets(AsyncMemoryBackend):
        @override
        async def expire_if_equals(
            self,
            key: str,
            value: bytes,
            ttl: float,
            /,
        ) -> bool:
            return False

    async def hold() -> None:
        async with AsyncLocks(Forgets()).lock("job", ttl=0.06):
            await asyncio.sleep(1)

    with pytest.raises(LockLostError) as raised:
        await hold()

    assert raised.value.reason is LockLoss.EXPIRED


def test_a_bug_of_the_extender_is_raised_after_the_block() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=0.06)
    lock.__enter__()

    backend.failure = ZeroDivisionError()
    time.sleep(0.1)

    with pytest.raises(ZeroDivisionError):
        lock.__exit__(None, None, None)


async def test_a_bug_of_the_async_extender_cancels_the_block_and_is_raised() -> None:
    backend = _AsyncExtensionsFail()
    locks = AsyncLocks(backend)
    finished = False

    async def hold() -> None:
        nonlocal finished
        async with locks.lock("job", ttl=0.06):
            backend.failure = ZeroDivisionError()
            await asyncio.sleep(1)
            finished = True

    with pytest.raises(ZeroDivisionError):
        await hold()

    assert not finished


def test_a_lock_lost_refuses_to_be_entered_inside_its_own_block() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=0.06)
    lock.__enter__()
    backend.failure = BackendError("the backend is down")
    time.sleep(0.1)

    with pytest.raises(RuntimeError, match="inside its own block"):
        lock.__enter__()

    with pytest.raises(LockLostError):
        lock.__exit__(None, None, None)


async def test_a_lock_cancelled_while_taken_is_given_back() -> None:
    locks = AsyncLocks(_AnswersLate())

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05), locks.lock("job", ttl=30):
            pass

    assert await locks.try_lock("job", ttl=30) is not None


async def test_an_async_lock_lost_cancels_the_block() -> None:
    backend = _AsyncExtensionsFail()
    locks = AsyncLocks(backend)
    finished = False

    async def hold() -> None:
        nonlocal finished
        async with locks.lock("job", ttl=0.06):
            backend.failure = BackendError("the backend is down")
            await asyncio.sleep(1)
            finished = True

    with pytest.raises(LockLostError):
        await hold()

    assert not finished


async def test_a_lock_of_two_holders_takes_two_and_refuses_a_third(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    first = await call(locks.try_lock, "export", ttl=10, max_holders=2)
    second = await call(locks.try_lock, "export", ttl=10, max_holders=2)

    third = await call(locks.try_lock, "export", ttl=10, max_holders=2)

    assert first is not None
    assert second is not None
    assert third is None


async def test_a_holder_that_leaves_frees_its_place(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    leaving = await call(locks.try_lock, "export", ttl=10, max_holders=2)
    await call(locks.try_lock, "export", ttl=10, max_holders=2)
    assert leaving is not None

    await run_block(leaving)

    assert await call(locks.try_lock, "export", ttl=10, max_holders=2) is not None


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_locked_runs_as_many_calls_at_once_as_it_has_holders(new_process_locks: NewLocks) -> None:
    locks = new_process_locks()
    assert isinstance(locks, AsyncLocks)
    running = peak = 0
    both_in = asyncio.Event()

    @locks.locked(ttl=10, max_holders=2)
    async def export(report_id: int) -> int:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        if running == 2:
            both_in.set()
        await asyncio.wait_for(both_in.wait(), timeout=5)
        # a third one inside, if the lock let it in, is counted meanwhile
        await asyncio.sleep(0.05)
        running -= 1
        return report_id

    exported = await asyncio.gather(*(export(report_id) for report_id in range(5)))

    assert exported == [0, 1, 2, 3, 4]
    assert peak == 2


def test_every_holder_of_a_lock_is_extended() -> None:
    locks = Locks(MemoryBackend())

    with locks.lock("export", ttl=0.15, max_holders=2), locks.lock("export", ttl=0.15, max_holders=2):
        # twice the ttl: only extensions keep both places
        time.sleep(0.3)
        held = locks.try_lock("export", ttl=1, max_holders=2)

    assert held is None


def test_a_lock_of_no_holders_is_refused() -> None:
    locks = Locks(MemoryBackend())

    with pytest.raises(InvalidOptionsError, match="max_holders is 0"):
        locks.lock("export", ttl=10, max_holders=0)


def test_a_lock_entered_again_is_extended_again() -> None:
    locks = Locks(MemoryBackend())
    lock = locks.lock("job", ttl=0.15)
    with lock:
        pass

    with lock:
        # twice the ttl: only extensions keep it
        time.sleep(0.3)
        held = locks.try_lock("job", ttl=1)

    assert held is None


async def test_an_async_lock_entered_again_is_still_cancelled_when_lost() -> None:
    backend = _AsyncExtensionsFail()
    lock = AsyncLocks(backend).lock("job", ttl=0.06)
    async with lock:
        pass

    async def hold() -> None:
        async with lock:
            backend.failure = BackendError("the backend is down")
            await asyncio.sleep(1)

    with pytest.raises(LockLostError):
        await hold()


def test_a_lock_keeps_apart_from_a_cached_function_of_the_same_key() -> None:
    backend = MemoryBackend()
    cache, locks = Cache(backend), Locks(backend)
    loads = 0

    @locks.locked(ttl=30, timeout=0.2)
    @cache(ttl=60)
    def report() -> int:
        nonlocal loads
        loads += 1
        return loads

    reports = [report(), report(), report()]

    assert reports == [1, 1, 1]


# Rate limits


async def test_a_fixed_window_refuses_calls_over_it_for_its_ban(new_process_limiter: NewLimiter) -> None:
    limiter = new_process_limiter()
    limit = FixedWindow(calls=2, per=60, ban_for=120)
    await call(limiter.count, limit, "api")
    await call(limiter.count, limit, "api")

    with pytest.raises(RateLimitedError) as refused:
        await call(limiter.count, limit, "api")

    assert refused.value.retry_after_seconds == 120


async def test_each_hold_of_a_lock_takes_a_greater_fence(new_process_locks: NewLocks) -> None:
    first_locks, second_locks = new_process_locks(), new_process_locks()
    first = await call(first_locks.try_lock, "report", ttl=10)
    assert first is not None
    first_fence = await call(first.fence)
    await run_block(first)
    second = await call(second_locks.try_lock, "report", ttl=10)
    assert second is not None

    second_fence = await call(second.fence)

    assert second_fence > first_fence > 0
    assert await call(second.fence) == second_fence


async def test_a_fence_goes_on_past_the_last_once_the_backend_lost_its_counter(side: Side) -> None:
    backend = side.memory()
    locks = side.new_locks(backend)
    first = await call(locks.try_lock, "report", ttl=10)
    assert first is not None
    first_fence = await call(first.fence)
    await run_block(first)
    await call(backend.delete_all)
    second = await call(locks.try_lock, "report", ttl=10)
    assert second is not None

    second_fence = await call(second.fence)

    assert second_fence > first_fence


async def test_the_fence_of_a_lock_not_held_is_refused(side: Side) -> None:
    lock = await call(side.new_locks().try_lock, "report", ttl=10)
    assert lock is not None
    await run_block(lock)

    with pytest.raises(RuntimeError, match="is not held"):
        await call(lock.fence)


def test_the_fence_of_a_lock_the_backend_no_longer_has_is_refused_as_lost() -> None:
    class Forgets(MemoryBackend):
        @override
        def expire_if_equals(
            self,
            key: str,
            value: bytes,
            ttl: float,
            /,
        ) -> bool:
            return False

    lock = Locks(Forgets()).try_lock("report", ttl=10)
    assert lock is not None

    with pytest.raises(LockLostError) as raised:
        lock.fence()

    assert raised.value.reason is LockLoss.EXPIRED


async def test_a_sliding_window_refuses_calls_over_it(new_process_limiter: NewLimiter, clock: Clock) -> None:
    clock.now = 1000.0
    limiter = new_process_limiter(clock=clock)
    for _ in range(3):
        await call(limiter.count, SlidingWindow.per_second(3), "api")

    with pytest.raises(RateLimitedError) as refused:
        await call(limiter.count, SlidingWindow.per_second(3), "api")

    assert 0 < refused.value.retry_after_seconds <= 2


async def test_a_sliding_window_lets_calls_through_once_it_passed(
    new_process_limiter: NewLimiter, clock: Clock
) -> None:
    clock.now = 1000.0
    limiter = new_process_limiter(clock=clock)
    for _ in range(3):
        await call(limiter.count, SlidingWindow.per_second(3), "api")

    clock.now += 2
    state = await call(limiter.count, SlidingWindow.per_second(3), "api")

    assert state is not None
    assert state.remaining == 2


async def test_a_token_bucket_lets_a_burst_through_and_refuses_past_it(
    new_process_limiter: NewLimiter, clock: Clock
) -> None:
    limiter = new_process_limiter(clock=clock)
    bucket = TokenBucket(calls=1, per=10, burst=3)
    passed = [await call(limiter.count, bucket, "api") for _ in range(3)]

    with pytest.raises(RateLimitedError) as refused:
        await call(limiter.count, bucket, "api")

    assert [state.remaining for state in passed if state is not None] == [2, 1, 0]
    assert refused.value.retry_after_seconds == pytest.approx(10)


async def test_a_token_bucket_gains_a_token_back_at_its_pace(new_process_limiter: NewLimiter, clock: Clock) -> None:
    first_limiter, second_limiter = new_process_limiter(clock=clock), new_process_limiter(clock=clock)
    bucket = TokenBucket(calls=1, per=10, burst=2)
    await call(first_limiter.count, bucket, "api")
    await call(second_limiter.count, bucket, "api")
    with pytest.raises(RateLimitedError):
        await call(first_limiter.count, bucket, "api")
    clock.now += 10

    state = await call(second_limiter.count, bucket, "api")

    assert state is not None
    assert state.remaining == 0
    assert state.reset_after_seconds == pytest.approx(20)


def test_a_token_bucket_that_changes_under_every_try_fails_the_call() -> None:
    class Contended(MemoryBackend):
        @override
        def set_if_equals(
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
        limiter = RateLimiter(Contended())
    bucket = TokenBucket.per_minute(5)
    limiter.count(bucket, "api")

    open_state = limiter.count(bucket, "api")

    assert open_state is None
    with pytest.raises(BackendError, match="changed under each"):
        limiter.count(bucket, "api", fail_open=False)


async def test_limits_on_one_key_count_apart(new_process_limiter: NewLimiter, clock: Clock) -> None:
    # at the start of a window, so the last one does not weigh
    clock.now = 1_000_000.0
    limiter = new_process_limiter(clock=clock)
    for _ in range(3):
        await call(limiter.count, SlidingWindow(calls=100, per=60), "ip:1")
        await call(limiter.count, FixedWindow(calls=100, per=60), "user:1")

    sliding = await call(limiter.count, SlidingWindow(calls=5, per=60), "ip:1")
    fixed = await call(limiter.count, FixedWindow(calls=3, per=3600), "user:1")

    assert sliding is not None
    assert fixed is not None
    assert (sliding.remaining, fixed.remaining) == (4, 2)


async def test_the_state_of_a_sliding_window(new_process_limiter: NewLimiter, clock: Clock) -> None:
    # at the start of a window, so the last one does not weigh
    clock.now = 1_000_000.0
    limiter = new_process_limiter(clock=clock)

    first = await call(limiter.count, SlidingWindow.per_second(3), "api")
    second = await call(limiter.count, SlidingWindow.per_second(3), "api", cost=2)

    assert first is not None
    assert second is not None
    assert (first.calls, first.remaining) == (3, 2)
    assert second.remaining == 0
    assert 0 < second.reset_after_seconds <= 1


async def test_the_state_of_a_fixed_window(new_process_limiter: NewLimiter) -> None:
    limiter = new_process_limiter()

    state = await call(limiter.count, FixedWindow(calls=5, per=60), "login", cost=3)

    assert state is not None
    assert state.remaining == 2
    assert 59 < state.reset_after_seconds <= 60


async def test_a_cost_over_the_limit_is_refused(new_process_limiter: NewLimiter) -> None:
    limiter = new_process_limiter()

    with pytest.raises(InvalidOptionsError):
        await call(limiter.count, SlidingWindow.per_second(3), "api", cost=4)


def test_closing_a_cache_closes_the_fallback_when_the_backend_fails_to_close() -> None:
    fallback = _RecordsClose()
    cache = Cache(_CloseFails(), fallback=Fallback(fallback))

    with pytest.raises(BackendError):
        cache.close()

    assert fallback.closed


def test_a_call_over_the_limit_is_refused_when_taking_back_its_count_fails() -> None:
    hook = RecordingHook()
    limiter = RateLimiter(_UndoFails(), hooks=[hook])
    limit = SlidingWindow(calls=1, per=60)
    limiter.count(limit, "api")

    with pytest.raises(RateLimitedError):
        limiter.count(limit, "api")

    assert [(event.operation, type(event.error)) for event in hook.errors] == [
        (Operation.RATE_LIMIT_REFUSAL, BackendError)
    ]


def test_a_call_over_a_fixed_window_is_refused_when_starting_its_ban_fails() -> None:
    hook = RecordingHook()
    limiter = RateLimiter(_BanFails(), hooks=[hook])
    limit = FixedWindow(calls=1, per=60, ban_for=600)
    limiter.count(limit, "api", fail_open=True)

    with pytest.raises(RateLimitedError):
        limiter.count(limit, "api", fail_open=True)

    assert [(event.operation, type(event.error)) for event in hook.errors] == [
        (Operation.RATE_LIMIT_REFUSAL, BackendError)
    ]


def test_a_hook_of_on_call_and_on_error_alone_hears_rate_limits_and_near_reads() -> None:
    hook = RecordingHook()
    limiter = RateLimiter(NearCacheBackend(MemoryBackend(), MemoryBackend(), hooks=[hook]), hooks=[hook])

    state = limiter.count(FixedWindow(calls=2, per=60, ban_for=60), "ip")

    assert state is not None
    assert state.remaining == 1
    assert hook.errors == []


async def test_a_slot_of_a_lock_is_not_the_key_of_another_lock(side: Side) -> None:
    locks = side.new_locks()
    await call(locks.try_lock, "report", ttl=30, max_holders=2)
    await call(locks.try_lock, "report", ttl=30, max_holders=2)

    another = await call(locks.try_lock, "report#1", ttl=30)

    assert another is not None


class _ExtensionsFail(MemoryBackend):
    """A backend that cannot extend a lock once failure is set: it raises it, as one down raises BackendError."""

    def __init__(self) -> None:
        super().__init__()

        self.failure: Exception | None = None
        self.once = False  # the failure is raised by the next extension alone
        self.raised = 0

    @override
    def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        failure = self.failure
        if failure is not None:
            if self.once:
                self.failure = None
            self.raised += 1
            raise failure
        return super().expire_if_equals(key, value, ttl)


class _AsyncExtensionsFail(AsyncMemoryBackend):
    """The async side of _ExtensionsFail."""

    def __init__(self) -> None:
        super().__init__()

        self.failure: Exception | None = None
        self.once = False  # the failure is raised by the next extension alone
        self.raised = 0

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        failure = self.failure
        if failure is not None:
            if self.once:
                self.failure = None
            self.raised += 1
            raise failure
        return await super().expire_if_equals(key, value, ttl)


class _AnswersLate(AsyncMemoryBackend):
    """Stores a lock at once and answers late, as a backend whose reply is still on its way."""

    __slots__ = ()

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        taken = await super().add(key, value, ttl=ttl)
        await asyncio.sleep(1)
        return taken


class _CloseFails(MemoryBackend):
    __slots__ = ()

    @override
    def close(self) -> None:
        msg = "the backend is down"
        raise BackendError(msg)


class _RecordsClose(MemoryBackend):
    __slots__ = ("closed",)

    def __init__(self) -> None:
        super().__init__()

        self.closed = False

    @override
    def close(self) -> None:
        self.closed = True
        super().close()


class _UndoFails(MemoryBackend):
    # the backend fails to take back the count of a refused call
    __slots__ = ()

    @override
    def incr(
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
        return super().incr(key, by, ttl=ttl)


class _BanFails(MemoryBackend):
    # the backend fails to start the ban of a fixed window
    __slots__ = ()

    @override
    def expire(self, key: str, ttl: float, /) -> bool:
        msg = "the backend is down"
        raise BackendError(msg)


@pytest.mark.parametrize(
    "limit",
    [SlidingWindow.per_minute(5), FixedWindow(calls=5, per=60), TokenBucket.per_minute(5)],
    ids=["sliding", "fixed", "bucket"],
)
async def test_peek_counts_nothing_and_reset_forgets_every_call(
    new_process_limiter: NewLimiter,
    clock: Clock,
    limit: Limit,
) -> None:
    limiter = new_process_limiter(clock=clock)
    for _ in range(5):
        await call(limiter.count, limit, "user:1")

    peeked = [(await call(limiter.peek, limit, "user:1")).remaining for _ in range(2)]
    await call(limiter.reset, limit, "user:1")
    after = await call(limiter.count, limit, "user:1")

    assert peeked == [0, 0]
    assert after is not None
    assert after.remaining == 4
