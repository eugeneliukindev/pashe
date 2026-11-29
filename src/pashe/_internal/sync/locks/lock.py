from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Self, final

from pashe._internal.locks.lock import BaseLock
from pashe._internal.sync.locks.locking import take
from pashe.errors import BackendError, LockLoss, LockLostError, LockTimeoutError

if TYPE_CHECKING:
    from types import TracebackType

    from pashe._internal.sync.backends.prefixed import PrefixedBackend
    from pashe._internal.sync.locks.locking import Lease
    from pashe.hooks import Hook


@final
class Lock(BaseLock):
    """A lock for a ``with`` block, held in the backend for every process over it.

    Locks.lock and Locks.try_lock make it. Entering the block waits for the lock, unless
    try_lock already took it. While the block runs, a thread extends the lock by ttl every third
    of ttl, so the block may run longer than ttl; the lock is released after the block. A sync
    block cannot be interrupted: if an extension fails, the block runs to its end and
    LockLostError is raised after it, unless the block raised an error of its own.

    Examples:
        >>> from pashe import Locks
        >>> from pashe.backends import MemoryBackend
        >>> locks = Locks(MemoryBackend())
        >>> with locks.lock("report", ttl=30) as lock:
        ...     lock.key
        'report'
    """

    __slots__ = ("_backend", "_bug", "_extender", "_lease", "_stop")

    def __init__(
        self,
        backend: PrefixedBackend,
        *,
        key: str,
        ttl: float,
        timeout: float | None = None,
        max_holders: int = 1,
        lease: Lease | None = None,
        hooks: Hook,
    ) -> None:
        """Made by the lock methods of Locks and AsyncLocks, not by hand.

        Args:
            backend: the backend of the locks, seen through their prefix.
            key: the name of the lock.
            ttl: how long the lock lives without an extension, in seconds, more than 0.
            timeout: the most entering waits, in seconds, 0 or more; None waits as long as it takes.
            max_holders: how many may hold the lock at once, 1 or more.
            lease: the slot try_lock already took; None takes one on entering.
            hooks: the hooks of the locks: a failed release of the lock goes to their on_error.
        """
        super().__init__(key=key, ttl=ttl, timeout=timeout, max_holders=max_holders, hooks=hooks)

        self._backend = backend
        self._lease = lease

        self._stop = threading.Event()
        self._extender: threading.Thread | None = None
        self._bug: Exception | None = None  # what failed the extender, raised by __exit__ on the thread of the block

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
            self._lease = take(
                self._backend, self._slots, self._ttl, timeout=self._timeout, key=self._key, hooks=self._hooks
            )
            if self._lease is None:
                raise LockTimeoutError(self._key, self._timeout)

        self._lost = None
        self._bug = None

        self._stop = threading.Event()  # the last block set the one before, and a lock may be entered again
        extender = threading.Thread(
            target=self._keep_extending, args=(self._lease,), name=f"pashe-lock-{self._key}", daemon=True
        )
        try:
            extender.start()
        except BaseException:  # no thread, such as none left to start: the lock is not held without one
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
        self._stop.set()
        extender = self._extender
        self._extender = None
        try:
            if extender is not None:
                extender.join()
        finally:  # an interrupt while it waits still releases the lock
            self._release()
        if self._bug is not None:
            raise self._bug
        if self._lost is not None and exc is None:
            raise self._lost

    def _release(self) -> None:
        if self._lease is None:
            return
        self._lease.release()
        self._lease = None

    def _keep_extending(self, lease: Lease) -> None:
        while not self._stop.wait(self._extend_interval):
            try:
                extended = lease.extend(self._ttl)
            except BackendError as error:
                lost = LockLostError(self._key, LockLoss.NOT_EXTENDED)
                lost.__cause__ = error
                self._lost = lost
                return
            except Exception as error:  # noqa: BLE001 - not dropped: __exit__ raises it on the thread of the block
                self._bug = error
                return
            if not extended:
                self._lost = LockLostError(self._key, LockLoss.EXPIRED)
                return
