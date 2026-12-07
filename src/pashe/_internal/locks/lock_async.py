from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Self, final

from pashe._internal.locks.lock_base import BaseLock
from pashe.errors import BackendError, LockLoss, LockLostError, LockTimeoutError

if TYPE_CHECKING:
    from types import TracebackType

    from pashe._internal.locks.leases_async import AsyncLease, AsyncLeases


@final
class AsyncLock(BaseLock):
    """Lock for ``async with``: if extensions fail until the lock expires, the block is cancelled.

    AsyncLocks.lock and AsyncLocks.try_lock make it. LockLostError is then raised in place of
    the cancellation, unless the block raised an error of its own.

    Examples:
        >>> import asyncio
        >>> from pashe import AsyncLocks
        >>> from pashe.backends import AsyncMemoryBackend
        >>> async def build_report() -> str:
        ...     locks = AsyncLocks(AsyncMemoryBackend())
        ...     async with locks.lock("report", ttl=30) as lock:
        ...         return lock.key
        >>> asyncio.run(build_report())
        'report'
    """

    __slots__ = ("_cancelled", "_exiting", "_extender", "_lease", "_leases", "_task")

    def __init__(
        self,
        leases: AsyncLeases,
        *,
        key: str,
        ttl: float,
        timeout: float | None = None,
        max_holders: int = 1,
        lease: AsyncLease | None = None,
    ) -> None:
        """Made by the lock methods of Locks and AsyncLocks, not by hand.

        Args:
            leases: takes the slots of the lock in the backend of the locks.
            key: the name of the lock.
            ttl: how long the lock lives without an extension, in seconds, more than 0.
            timeout: the most entering waits, in seconds, 0 or more; None waits as long as it takes.
            max_holders: how many may hold the lock at once, 1 or more.
            lease: the slot try_lock already took; None takes one on entering.
        """
        super().__init__(key=key, ttl=ttl, timeout=timeout, max_holders=max_holders)

        self._leases = leases
        self._lease = lease

        self._task: asyncio.Task[object] | None = None
        self._extender: asyncio.Task[None] | None = None
        self._cancelled = False
        self._exiting = False

    async def fence(self) -> int:
        """Return the fence of this hold: a number greater than the fence of every holder of the lock before.

        Give it to the storage the block writes to, and have it refuse a write with a fence lower than the last it saw:
        then a holder that lost the lock, as after a long pause, writes nothing over the next one. The first call of a
        hold asks the backend, the next ones return the same number. The counter lives in the backend with no ttl; one
        the backend evicts goes on from the clock in microseconds, past the fences it gave.

        Returns:
            The fence, a positive int.

        Raises:
            RuntimeError: the lock is not held.
            LockLostError: the lock expired, and someone else may hold it now.

        Examples:
            >>> import asyncio
            >>> from pashe import AsyncLocks
            >>> from pashe.backends import AsyncMemoryBackend
            >>> async def fences() -> bool:
            ...     locks = AsyncLocks(AsyncMemoryBackend())
            ...     async with locks.lock("report", ttl=30) as lock:
            ...         first = await lock.fence()
            ...     async with locks.lock("report", ttl=30) as lock:
            ...         return await lock.fence() > first
            >>> asyncio.run(fences())
            True
        """
        if self._lease is None:
            msg = f"the lock {self._key!r} is not held: take its fence inside its block"
            raise RuntimeError(msg)
        fence = await self._lease.fence(self._ttl)
        if fence is None:
            raise LockLostError(self._key, LockLoss.EXPIRED)
        return fence

    async def __aenter__(self) -> Self:
        """Take the lock, waiting while someone else holds it, and start extending it.

        Returns:
            The lock.

        Raises:
            LockTimeoutError: the lock stayed busy for the whole timeout.
            RuntimeError: the lock is entered inside its own block: the inner exit would release it.
        """
        if self._extender is not None:
            msg = f"the lock {self._key!r} is entered inside its own block; take another lock object"
            raise RuntimeError(msg)

        if self._lease is None:
            self._lease = await self._leases.acquire(self._slots, self._ttl, timeout=self._timeout, key=self._key)
            if self._lease is None:
                raise LockTimeoutError(self._key, self._timeout)

        self._lost = None
        self._cancelled = False
        self._exiting = False

        self._task = asyncio.current_task()
        self._extender = asyncio.create_task(self._extend_until_stopped(self._lease))
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop extending and release the lock, also when the block was cancelled.

        Args:
            exc_type: the type of the error the block raised, if it did.
            exc: the error the block raised, if it did.
            traceback: the traceback of that error.

        Raises:
            LockLostError: the lock was lost while the block ran, and the block raised nothing
                but the cancellation of the lost lock.
            Exception: the extender failed with a bug, whatever the block raised.
        """
        self._exiting = True
        extender = self._extender
        self._extender = None
        try:
            if extender is not None:
                extender.cancel()
                # unlike await, never raises the extender's cancel
                await asyncio.wait({extender})
        finally:
            # a task cancelled here, or in the block, still releases the lock
            await asyncio.shield(self._release())

        others_cancelled = self._cancelled and self._task is not None and self._task.uncancel() > 0
        bug = None if extender is None or extender.cancelled() else extender.exception()
        if bug is not None:
            raise bug

        if self._lost is None or others_cancelled:
            # when someone else cancelled the task too, their cancellation goes on
            return
        if exc is None or isinstance(exc, asyncio.CancelledError):
            raise self._lost

    async def _extend_until_stopped(self, lease: AsyncLease) -> None:  # noqa: WPS231 - one loop: extend, retry or lose
        held_until = time.monotonic() + self._ttl
        pause = self._extend_interval
        while True:
            await asyncio.sleep(pause)
            asked_at = time.monotonic()
            try:
                extended = await lease.extend(self._ttl)
            except BackendError as error:
                # a blip of the backend: the lock is still held, so try again before it expires
                retry = self._retry_pause(held_until)
                if retry is not None:
                    pause = retry
                    continue
                lost = LockLostError(self._key, LockLoss.NOT_EXTENDED)
                lost.__cause__ = error
                self._lose(lost)
                return
            except Exception:
                # no longer extended, the lock expires under the block; __aexit__ raises it
                self._stop_block()
                raise

            if not extended:
                self._lose(LockLostError(self._key, LockLoss.EXPIRED))
                return
            held_until = asked_at + self._ttl
            pause = self._extend_interval

    async def _release(self) -> None:
        if self._lease is None:
            return
        await self._lease.release()
        self._lease = None

    def _lose(self, lost: LockLostError) -> None:
        self._lost = lost
        self._stop_block()

    def _stop_block(self) -> None:
        if self._task is not None and not self._exiting:
            self._cancelled = True
            # someone else may hold the lock now
            self._task.cancel()
