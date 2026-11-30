from __future__ import annotations

import asyncio
import enum
import functools
from typing import TYPE_CHECKING, final

from pashe.errors import BackendError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.async_.cache.loads import AsyncBackgroundTasks
    from pashe._internal.async_.locks.locking import AsyncLease, AsyncLoadLocks
    from pashe._internal.cache.answer import Answer
    from pashe.hooks import Hook


@final
class AsyncRevalidation[R]:
    # The loads of an entry that run apart from the call it answers: one per key across processes,
    # under a lock in the backend, in the background tasks of the cache.
    __slots__ = ("_background", "_hooks", "_load_locks", "_revalidate_for", "_slow_after")

    def __init__(
        self,
        *,
        load_locks: AsyncLoadLocks,
        background: AsyncBackgroundTasks,
        slow_after: float,
        revalidate_for: float,
        hooks: Hook,
    ) -> None:
        self._load_locks = load_locks
        self._background = background
        self._slow_after = slow_after
        self._revalidate_for = revalidate_for
        self._hooks = hooks

    async def start(self, key: str, load: AsyncLoadAndKeep[R]) -> None:
        """Revalidate in the background, unless another call does already; the call answers at once."""
        lease = await self._take(key)
        if isinstance(lease, _NotTaken):
            return

        task = self._background.add_task(self._run, load, lease, timeout_seconds=self._revalidate_for)
        if task is None:
            await lease.release()
        else:
            self._leave(key, task)

    async def wait_at_most_slow_after(
        self,
        key: str,
        *,
        apart: AsyncLoadAndKeep[R],
        within: AsyncLoadAndKeep[R],
    ) -> Answer[R] | None:
        """The load, if it ends within Stale.slow_after.

        None when it is slower or another call revalidates already, and the stale result
        answers. A slower load goes on in the background. ``within``: the load when there is no
        background to run apart in.
        """
        taken = await self._take(key)
        if taken is _NotTaken.BUSY:
            return None
        # with no lock to take, the call still needs its load
        lease = None if isinstance(taken, _NotTaken) else taken

        task = self._background.add_task(self._run, apart, lease, timeout_seconds=self._revalidate_for)
        if task is None:
            return await self._run(within, lease, timeout_seconds=None)

        read = False
        try:
            await asyncio.wait({task}, timeout=self._slow_after)
            read = task.done()
        finally:
            if not read:
                self._leave(key, task)
        return task.result() if read else None

    async def _take(self, key: str) -> AsyncLease | _NotTaken:
        """The lock of the revalidation of key: held as long as a load apart may take, so a slow load still stores."""
        try:
            lease = await self._load_locks.try_take_revalidation(key, self._revalidate_for)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.REVALIDATION_LOCK, key, error))
            return _NotTaken.UNAVAILABLE
        return _NotTaken.BUSY if lease is None else lease

    async def _run(
        self,
        load: AsyncLoadAndKeep[R],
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

    def _leave(self, key: str, task: asyncio.Task[Answer[R]]) -> None:
        """Let task go on with nobody to wait for it: the hooks hear of its error, which no call gets."""
        task.add_done_callback(functools.partial(self._report_unread, key))

    def _report_unread(self, key: str, task: asyncio.Task[Answer[R]]) -> None:
        if task.cancelled():
            return
        error = task.exception()
        if isinstance(error, Exception):
            self._hooks.on_error(Failure(Operation.REVALIDATION, key, error))


type AsyncLoadAndKeep[R] = Callable[[], Awaitable[Answer[R]]]


@final
class _NotTaken(enum.Enum):
    # why the lock of a revalidation is not held; UNAVAILABLE: the backend failed
    BUSY = enum.auto()
    UNAVAILABLE = enum.auto()
