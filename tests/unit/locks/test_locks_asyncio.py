"""Locks of tasks: an async block is cancelled once its lock is lost, and a lock cancelled while taken is given back."""

from __future__ import annotations

import asyncio
from typing import override

import pytest

from pashe import AsyncLocks
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError, LockLoss, LockLostError
from tests.harness.helpers import LOOP_BLOCK_SECONDS, NewAsyncLocks


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_async_locks_of_one_key_run_one_at_a_time(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
    order: list[str] = []

    async def worker(name: str) -> None:
        async with locks.lock("job", ttl=1):
            order.append(name)
            await asyncio.sleep(0.02)
            order.append(name)

    await asyncio.gather(worker("a"), worker("b"))

    assert order in (["a", "a", "b", "b"], ["b", "b", "a", "a"])


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_a_task_cancelled_as_its_lock_block_ends_still_releases_the_lock(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()

    async def worker() -> None:
        async with locks.lock("job", ttl=30):
            # lands while the exit waits for the extender
            asyncio.get_running_loop().call_soon(task.cancel)

    task = asyncio.create_task(worker())
    with pytest.raises(asyncio.CancelledError):
        await task

    assert await locks.try_lock("job", ttl=30) is not None


async def test_one_failed_async_extension_keeps_the_lock_and_the_block() -> None:
    backend = _AsyncExtensionsFail()
    finished = False

    async with AsyncLocks(backend).lock("job", ttl=1):  # room for a slow runner to extend it after the blip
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


@pytest.mark.no_leaks(threads=False, blocking_threshold=LOOP_BLOCK_SECONDS)
async def test_locked_runs_as_many_calls_at_once_as_it_has_holders(new_async_locks: NewAsyncLocks) -> None:
    locks = new_async_locks()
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


class _AsyncExtensionsFail(AsyncMemoryBackend):
    """A backend that cannot extend a lock once failure is set: it raises it, as one down raises BackendError."""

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
