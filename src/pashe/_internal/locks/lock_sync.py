from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Self, final

from pashe._internal.locks.lock_base import BaseLock
from pashe.errors import BackendError, LockLoss, LockLostError, LockTimeoutError

if TYPE_CHECKING:
    from types import TracebackType

    from pashe._internal.locks.leases_sync import Lease, Leases


@final
class Lock(BaseLock):
    """A lock for a ``with`` block, held in the backend for every process over it.

    Locks.lock and Locks.try_lock make it. Entering the block waits for the lock, unless
    try_lock acquired it already. While the block runs, a thread extends the lock by ttl every third
    of ttl, so the block may run longer than ttl; the lock is released after the block. A sync
    block cannot be interrupted: if extensions fail until the lock expires, the block runs to its end and
    LockLostError is raised after it, unless the block raised an error of its own.

    Examples:
        >>> from pashe import Locks
        >>> from pashe.backends import MemoryBackend
        >>> locks = Locks(MemoryBackend())
        >>> with locks.lock("report", ttl=30) as lock:
        ...     lock.key
        'report'
    """

    __slots__ = ("_extender", "_failure", "_lease", "_leases", "_stopped")

    def __init__(
        self,
        leases: Leases,
        *,
        key: str,
        ttl: float,
        timeout: float | None = None,
        max_holders: int = 1,
        lease: Lease | None = None,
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

        self._stopped = threading.Event()
        self._extender: threading.Thread | None = None
        self._failure: Exception | None = None

    def fence(self) -> int:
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
            >>> from pashe import Locks
            >>> from pashe.backends import MemoryBackend
            >>> locks = Locks(MemoryBackend())
            >>> with locks.lock("report", ttl=30) as lock:
            ...     first = lock.fence()
            >>> with locks.lock("report", ttl=30) as lock:
            ...     lock.fence() > first
            True
        """
        if self._lease is None:
            msg = f"the lock {self._key!r} is not held: take its fence inside its block"
            raise RuntimeError(msg)
        fence = self._lease.fence(self._ttl)
        if fence is None:
            raise LockLostError(self._key, LockLoss.EXPIRED)
        return fence

    def __enter__(self) -> Self:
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
            self._lease = self._leases.acquire(self._slots, self._ttl, timeout=self._timeout, key=self._key)
            if self._lease is None:
                raise LockTimeoutError(self._key, self._timeout)

        self._lost = None
        self._failure = None

        self._stopped = threading.Event()
        extender = threading.Thread(
            target=self._extend_until_stopped, args=(self._lease,), name=f"pashe-lock-{self._key}", daemon=True
        )
        try:
            extender.start()
        except BaseException:
            # no thread, such as none left to start: the lock is not held without one
            self._release()
            raise
        self._extender = extender
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop extending and release the lock.

        Args:
            exc_type: the type of the error the block raised, if it did.
            exc: the error the block raised, if it did.
            traceback: the traceback of that error.

        Raises:
            LockLostError: the lock was lost while the block ran, and the block raised nothing.
            Exception: the extender failed with a bug, whatever the block raised.
        """
        self._stopped.set()
        extender = self._extender
        self._extender = None
        try:
            if extender is not None:
                extender.join()
        finally:
            # an interrupt while it waits still releases the lock
            self._release()

        if self._failure is not None:
            raise self._failure
        if self._lost is not None and exc is None:
            raise self._lost

    def _extend_until_stopped(self, lease: Lease) -> None:  # noqa: WPS231 - one loop: extend, retry or lose
        held_until = time.monotonic() + self._ttl
        pause = self._extend_interval
        while not self._stopped.wait(pause):
            asked_at = time.monotonic()
            try:
                extended = lease.extend(self._ttl)
            except BackendError as error:
                # a blip of the backend: the lock is still held, so try again before it expires
                retry = self._retry_pause(held_until)
                if retry is not None:
                    pause = retry
                    continue
                lost = LockLostError(self._key, LockLoss.NOT_EXTENDED)
                lost.__cause__ = error
                self._lost = lost
                return
            except Exception as error:  # noqa: BLE001 - not dropped: __exit__ raises it on the thread of the block
                self._failure = error
                return

            if not extended:
                self._lost = LockLostError(self._key, LockLoss.EXPIRED)
                return
            held_until = asked_at + self._ttl
            pause = self._extend_interval

    def _release(self) -> None:
        if self._lease is None:
            return
        self._lease.release()
        self._lease = None
