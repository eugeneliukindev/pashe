from __future__ import annotations

import asyncio
import functools
from typing import TYPE_CHECKING, final

from pashe.errors import BackendError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.async_.locks.locking import AsyncLease, AsyncLoadLocks
    from pashe._internal.async_.tasks import AsyncBackgroundTasks
    from pashe._internal.cache.answer import Answer
    from pashe._internal.cache.call import Call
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

    async def start(self, call: Call, load_and_keep: AsyncLoadAndKeep[R]) -> None:
        """Revalidate in the background, unless another call does already; the call answers at once."""
        # held as long as a load in the background may take, not the window: a slow load still stores
        try:
            lease = await self._load_locks.try_take_revalidation(call.key, self._revalidate_for)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.REVALIDATION_LOCK, call.key, error))
            return
        if lease is None:
            return

        task = self._background.add_task(
            self._load, call.restarted(), load_and_keep, lease=lease, within=self._revalidate_for
        )
        if task is None:
            await lease.release()

    async def wait_at_most_slow_after(self, call: Call, load_and_keep: AsyncLoadAndKeep[R]) -> Answer[R] | None:
        """The load, if it ends within Stale.slow_after.

        None when it is slower or another call revalidates already, and the stale result
        answers. A slower load goes on in the background.
        """
        lease: AsyncLease | None
        try:
            lease = await self._load_locks.try_take_revalidation(call.key, self._revalidate_for)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.REVALIDATION_LOCK, call.key, error))
            lease = None
        else:
            if lease is None:
                return None

        answered = asyncio.Event()
        task = self._background.add_task(
            self._load,
            call.restarted(),
            load_and_keep,
            lease=lease,
            within=self._revalidate_for,
            answered=answered,
        )

        if task is None:
            return await self._load(call, load_and_keep, lease=lease, within=None, answered=answered)

        read = False
        try:
            await asyncio.wait({task}, timeout=self._slow_after)
            read = task.done()
        finally:
            if not read:
                answered.set()
                # a load that fails as the caller stops waiting may raise into the task: nobody reads it there
                task.add_done_callback(functools.partial(self._report_unread, call.key))
        return task.result() if read else None

    async def _load(
        self,
        call: Call,
        load_and_keep: AsyncLoadAndKeep[R],
        *,
        lease: AsyncLease | None,
        within: float | None,
        answered: asyncio.Event | None = None,
    ) -> Answer[R] | None:
        try:
            # A background load must not outlive its lock; a thread cannot be interrupted, so the sync side waits.
            async with asyncio.timeout(within):
                return await load_and_keep(call)
        except Exception as error:
            if answered is not None and not answered.is_set():
                raise
            self._hooks.on_error(Failure(Operation.REVALIDATION, call.key, error))
            return None
        finally:
            if lease is not None:
                await lease.release()

    def _report_unread(self, key: str, task: asyncio.Task[Answer[R] | None]) -> None:
        if task.cancelled():
            return
        error = task.exception()
        if isinstance(error, Exception):
            self._hooks.on_error(Failure(Operation.REVALIDATION, key, error))


type AsyncLoadAndKeep[R] = Callable[[Call], Awaitable[Answer[R]]]
