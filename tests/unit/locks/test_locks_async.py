"""Locks: a lock is held by one, or by as many holders as it has, until its block ends, and each hold takes a fence."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, override

import pytest

from pashe import AsyncLocks
from pashe.backends import AsyncMemoryBackend
from pashe.errors import InvalidOptionsError, LockLoss, LockLostError, LockTimeoutError

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import NewAsyncCache, NewAsyncLocks


async def test_a_lock_is_held_while_its_block_runs(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    async with locks.lock("job", ttl=1) as lease:
        held = await locks.try_lock("job", ttl=1)

    assert lease.key == "job"
    assert held is None
    assert await locks.try_lock("job", ttl=1) is not None


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(lambda locks: locks.lock("job", ttl=0), "ttl is 0", id="lock-for-no-time"),
        pytest.param(lambda locks: locks.lock("job", ttl=30, timeout=-1), "timeout is -1", id="negative-wait"),
        pytest.param(
            lambda locks: locks.locked(ttl=30, timeout=-1),
            "timeout is -1",
            id="negative-wait-of-a-decorator",
        ),
    ],
)
def test_lock_options_that_cannot_work_are_refused_before_the_lock_is_taken(
    make: Callable[[AsyncLocks], object],
    message: str,
    new_async_locks: NewAsyncLocks,
) -> None:
    locks = new_async_locks()

    with pytest.raises(InvalidOptionsError, match=message):
        make(locks)


def test_a_lock_of_no_holders_is_refused(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    with pytest.raises(InvalidOptionsError, match="max_holders is 0"):
        locks.lock("export", ttl=10, max_holders=0)


def test_a_lock_shows_its_key_and_options(new_async_locks: NewAsyncLocks) -> None:
    lock = new_async_locks().lock("report", ttl=30, max_holders=2)

    shown = repr(lock)

    assert shown == f"{type(lock).__name__}('report', ttl=30.0, timeout=None, max_holders=2)"


async def test_try_lock_takes_a_free_lock(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    lock = await locks.try_lock("job", ttl=10)

    assert lock is not None


async def test_try_lock_of_a_held_lock_answers_none(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    await locks.try_lock("job", ttl=10)

    lock = await locks.try_lock("job", ttl=10)

    assert lock is None


async def test_the_block_of_a_lock_releases_it(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    lock = await locks.try_lock("job", ttl=10)
    assert lock is not None

    async with lock:
        pass

    assert await locks.try_lock("job", ttl=10) is not None


async def test_a_lock_entered_inside_its_own_block_is_refused(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    lock = locks.lock("job", ttl=30)
    async with lock:
        with pytest.raises(RuntimeError, match="inside its own block"):
            await lock.__aenter__()
        held = await locks.try_lock("job", ttl=30) is None

    assert held


async def test_a_lock_that_stays_busy_raises_after_its_timeout(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    await locks.try_lock("job", ttl=5)
    lock = locks.lock("job", ttl=5, timeout=0.05)

    with pytest.raises(LockTimeoutError):
        await lock.__aenter__()


async def test_a_lock_of_two_holders_takes_two_and_refuses_a_third(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    first = await locks.try_lock("export", ttl=10, max_holders=2)
    second = await locks.try_lock("export", ttl=10, max_holders=2)

    third = await locks.try_lock("export", ttl=10, max_holders=2)

    assert first is not None
    assert second is not None
    assert third is None


async def test_a_holder_that_leaves_frees_its_place(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    leaving = await locks.try_lock("export", ttl=10, max_holders=2)
    await locks.try_lock("export", ttl=10, max_holders=2)
    assert leaving is not None

    async with leaving:
        pass

    assert await locks.try_lock("export", ttl=10, max_holders=2) is not None


async def test_each_hold_of_a_lock_takes_a_greater_fence(new_async_locks: NewAsyncLocks) -> None:
    first_locks, second_locks = new_async_locks(), new_async_locks()
    first = await first_locks.try_lock("report", ttl=10)
    assert first is not None
    first_fence = await first.fence()
    async with first:
        pass
    second = await second_locks.try_lock("report", ttl=10)
    assert second is not None

    second_fence = await second.fence()

    assert second_fence > first_fence > 0
    assert await second.fence() == second_fence


async def test_a_fence_goes_on_past_the_last_once_the_backend_lost_its_counter() -> None:
    backend = AsyncMemoryBackend()
    locks = AsyncLocks(backend)
    first = await locks.try_lock("report", ttl=10)
    assert first is not None
    first_fence = await first.fence()
    async with first:
        pass
    await backend.delete_all()
    second = await locks.try_lock("report", ttl=10)
    assert second is not None

    second_fence = await second.fence()

    assert second_fence > first_fence


async def test_the_fence_of_a_lock_not_held_is_refused(new_async_locks: NewAsyncLocks) -> None:
    lock = await new_async_locks().try_lock("report", ttl=10)
    assert lock is not None
    async with lock:
        pass

    with pytest.raises(RuntimeError, match="is not held"):
        await lock.fence()


async def test_a_slot_of_a_lock_is_not_the_key_of_another_lock(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    await locks.try_lock("report", ttl=30, max_holders=2)
    await locks.try_lock("report", ttl=30, max_holders=2)

    another = await locks.try_lock("report#1", ttl=30)

    assert another is not None


async def test_a_lock_the_backend_no_longer_has_is_lost_as_expired() -> None:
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
            await asyncio.sleep(0.1)

    with pytest.raises(LockLostError) as raised:
        await hold()

    assert raised.value.reason is LockLoss.EXPIRED


async def test_the_fence_of_a_lock_the_backend_no_longer_has_is_refused_as_lost() -> None:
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

    lock = await AsyncLocks(Forgets()).try_lock("report", ttl=10)
    assert lock is not None

    with pytest.raises(LockLostError) as raised:
        await lock.fence()

    assert raised.value.reason is LockLoss.EXPIRED


async def test_every_holder_of_a_lock_is_extended(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    async with locks.lock("export", ttl=0.15, max_holders=2), locks.lock("export", ttl=0.15, max_holders=2):
        # twice the ttl: only extensions keep both places
        await asyncio.sleep(0.3)
        held = await locks.try_lock("export", ttl=1, max_holders=2)

    assert held is None


async def test_a_lock_entered_again_is_extended_again(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    lock = locks.lock("job", ttl=0.15)
    async with lock:
        pass

    async with lock:
        # twice the ttl: only extensions keep it
        await asyncio.sleep(0.3)
        held = await locks.try_lock("job", ttl=1)

    assert held is None


async def test_a_lock_keeps_apart_from_a_cached_function_of_the_same_key(
    new_async_locks: NewAsyncLocks,
    new_async_cache: NewAsyncCache,
) -> None:
    locks = new_async_locks()
    cache = new_async_cache()
    loads = 0

    @locks.locked(ttl=30, timeout=0.2)
    @cache(ttl=60)
    async def report() -> int:
        nonlocal loads
        loads += 1
        return loads

    reports = [await report(), await report(), await report()]

    assert reports == [1, 1, 1]


async def test_decorated_methods_keep_working(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    class Reports:
        @locks.locked(ttl=5, key="report:{report_id}")
        async def build(self, report_id: int) -> int:
            return report_id * 10

    assert await Reports().build(4) == 40
