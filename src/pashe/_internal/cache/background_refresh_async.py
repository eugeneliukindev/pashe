from __future__ import annotations

import asyncio
import enum
import functools
from typing import TYPE_CHECKING, final

from pashe._internal.keys.layout import KeyPrefix
from pashe.errors import BackendError
from pashe.hooks import ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.cache.answer import Answer
    from pashe._internal.cache.background_tasks_async import AsyncBackgroundTasks
    from pashe._internal.locks.leases_async import AsyncLease, AsyncLeases
    from pashe.hooks import Hook

type AsyncLoadAndSet[R] = Callable[[], Awaitable[Answer[R]]]


@final
class AsyncBackgroundRefresh[R]:
    # The loads of an entry that run apart from the call it answers: one per key across processes,
    # under a lock in the backend, in the background tasks of the cache.
    __slots__ = ("_background", "_hooks", "_leases", "_refresh_timeout")

    def __init__(
        self,
        *,
        leases: AsyncLeases,
        background: AsyncBackgroundTasks,
        refresh_timeout: float,
        hooks: Hook,
    ) -> None:
        self._leases = leases
        self._background = background
        self._refresh_timeout = refresh_timeout
        self._hooks = hooks

    async def start(self, key: str, load: AsyncLoadAndSet[R]) -> None:
        """Refresh in the background, unless another call does already; the call answers at once."""
        lease = await self._acquire(key)
        if isinstance(lease, _NotAcquired):
            return

        task = self._background.spawn(self._load_and_release, load, lease, timeout_seconds=self._refresh_timeout)
        if task is None:
            await lease.release()
        else:
            self._on_done(key, task)

    async def start_and_wait(
        self,
        key: str,
        load: AsyncLoadAndSet[R],
        *,
        slow_after: float,
    ) -> Answer[R] | None:
        """The load, if it ends within slow_after.

        None when it is slower or another call refreshes already, and the stale result
        answers. A slower load goes on in the background.
        """
        acquired = await self._acquire(key)
        if acquired is _NotAcquired.BUSY:
            return None
        # the backend failed: no lock to take, but the call still needs its load
        lease = None if isinstance(acquired, _NotAcquired) else acquired

        task = self._background.spawn(self._load_and_release, load, lease, timeout_seconds=self._refresh_timeout)
        if task is None:
            return await self._load_and_release(load, lease, timeout_seconds=None)

        read = False
        try:
            await asyncio.wait({task}, timeout=slow_after)
            read = task.done()
        finally:
            if not read:
                self._on_done(key, task)

        return task.result() if read else None

    async def _acquire(self, key: str) -> AsyncLease | _NotAcquired:
        """The lock of the refresh of key: held as long as a load apart may take, so a slow load still stores."""
        try:
            lease = await self._leases.try_acquire((KeyPrefix.REFRESH_LOCK + key,), self._refresh_timeout, key=key)
        except BackendError as error:
            self._hooks.on_error(ErrorEvent(Operation.REFRESH_LOCK, key, error))
            return _NotAcquired.UNAVAILABLE
        return _NotAcquired.BUSY if lease is None else lease

    async def _load_and_release(
        self,
        load: AsyncLoadAndSet[R],
        lease: AsyncLease | None,
        *,
        timeout_seconds: float | None,
    ) -> Answer[R]:
        try:
            # A background load must not outlive its lock; a thread cannot be interrupted, so the sync side waits.
            async with asyncio.timeout(timeout_seconds):
                return await load()
        finally:
            if lease is not None:
                await lease.release()

    def _on_done(self, key: str, task: asyncio.Task[Answer[R]]) -> None:
        """Let task go on with nobody to wait for it: the hooks hear of its error, which no call gets."""
        task.add_done_callback(functools.partial(self._report_unread, key))

    def _report_unread(self, key: str, task: asyncio.Task[Answer[R]]) -> None:
        if task.cancelled():
            return

        error = task.exception()
        if isinstance(error, Exception):
            self._hooks.on_error(ErrorEvent(Operation.REFRESH, key, error))


@final
class _NotAcquired(enum.Enum):
    # why the lock of a refresh is not held; UNAVAILABLE: the backend failed
    BUSY = enum.auto()
    UNAVAILABLE = enum.auto()
