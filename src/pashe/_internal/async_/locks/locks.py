from __future__ import annotations

import functools
import warnings
from typing import TYPE_CHECKING, final, override

from pashe._internal.async_.backends.backend import AsyncBackend
from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
from pashe._internal.async_.locks.lock import AsyncLock
from pashe._internal.async_.locks.locking import atry_take
from pashe._internal.async_.tasks import validate_async
from pashe._internal.checks import validate_type
from pashe._internal.hooks import Hooks
from pashe._internal.keys.function import KeyFormat
from pashe._internal.layout import KeyPrefix
from pashe._internal.locks.lock import lock_slots, parse_lock_max_holders, parse_lock_timeout, parse_lock_ttl
from pashe.errors import OneProcessWarning

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.async_.tasks import AsyncDecorator
    from pashe.hooks import Hook
    from pashe.options import Duration


@final
class AsyncLocks:
    """Locks in a backend, held for every process over it: one holder at a time, or max_holders of them.

    The locks live under prefix + ``"__lock:"``, apart from the entries of a cache over the same
    backend and prefix. They close nothing: the backend belongs to whoever made it.

    Examples:
        >>> from pashe import AsyncLocks
        >>> from pashe.backends import AsyncMemoryBackend
        >>> locks = AsyncLocks(AsyncMemoryBackend(), prefix="app:")
        >>> async with locks.lock("report", ttl=30):
        ...     pass
    """

    __slots__ = ("_backend", "_hooks", "_key_format", "_prefix")

    def __init__(
        self,
        backend: AsyncBackend,
        /,
        *,
        prefix: str = "",
        hooks: list[Hook] | tuple[Hook, ...] = (),
        key_secret: str | bytes | None = None,
    ) -> None:
        """Create the locks of backend.

        Args:
            backend: where the locks live.
            prefix: put in front of every lock, as a cache puts its own in front of its keys.
            hooks: what the locks tell about themselves: a release that fails goes to on_error.
            key_secret: the secret of ``{name:hmac}`` in the key templates of locked.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: key_secret is shorter than 16 bytes.
        """
        validate_type("backend", backend, AsyncBackend)
        validate_type("prefix", prefix, str)
        if not backend.shared_by_processes:
            msg = (
                "the locks live in this process alone, so a lock one worker holds doesn't hold off another: "
                "use a shared backend, or silence OneProcessWarning if the service runs one process"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        self._backend = AsyncPrefixedBackend(backend, prefix + KeyPrefix.LOCK)
        self._prefix = prefix
        self._hooks = Hooks(hooks)
        self._key_format = KeyFormat(key_secret, owner=type(self).__name__)

    def lock(
        self,
        key: str,
        /,
        *,
        ttl: Duration,
        timeout: Duration | None = None,
        max_holders: int = 1,
    ) -> AsyncLock:
        """Return the lock key for a ``with`` block, held in the backend for every process over it.

        Entering the block waits while max_holders others hold the lock; the lock is extended every
        third of ttl while the block runs, so the block may run longer than ttl, and released
        after; ttl frees it if its holder dies. A lock lost meanwhile raises LockLostError:
        a sync block runs to its end first, an async block is cancelled.

        Args:
            key: the name of the lock.
            ttl: how long the lock lives without an extension: seconds or a timedelta.
            timeout: the most entering the block waits: seconds or a timedelta; None waits as
                long as it takes.
            max_holders: how many may hold the lock at once, such as 3 for at most three reports
                built together; every use of a key takes the same max_holders.

        Returns:
            The lock, for a ``with`` block.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            LockTimeoutError: on entering the block, the lock stayed busy for timeout seconds.
            InvalidOptionsError: ttl is not positive, timeout is negative, or max_holders is less than 1.

        Examples:
            >>> from pashe import AsyncLocks
            >>> from pashe.backends import AsyncMemoryBackend
            >>> locks = AsyncLocks(AsyncMemoryBackend())
            >>> async with locks.lock("report", ttl=30):
            ...     pass
            >>> async with locks.lock("export", ttl=30, max_holders=3):
            ...     pass
        """
        validate_type("key", key, str)
        return AsyncLock(
            self._backend,
            key=key,
            ttl=parse_lock_ttl(ttl),
            timeout=parse_lock_timeout(timeout),
            max_holders=parse_lock_max_holders(max_holders),
            hooks=self._hooks,
        )

    async def try_lock(
        self,
        key: str,
        /,
        *,
        ttl: Duration,
        max_holders: int = 1,
    ) -> AsyncLock | None:
        """Take the lock key now if it is free, for a ``with`` block.

        The block releases it; a lock taken and never used in a block expires after ttl.

        Args:
            key: the name of the lock.
            ttl: how long the lock lives without an extension: seconds or a timedelta.
            max_holders: as in lock.

        Returns:
            The lock, taken, for a ``with`` block; None if max_holders others hold it.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: ttl is not positive, or max_holders is less than 1.

        Examples:
            >>> from pashe import AsyncLocks
            >>> from pashe.backends import AsyncMemoryBackend
            >>> locks = AsyncLocks(AsyncMemoryBackend())
            >>> lock = await locks.try_lock("report", ttl=30)
            >>> await locks.try_lock("report", ttl=30) is None
            True
            >>> async with lock:
            ...     pass
        """
        validate_type("key", key, str)
        ttl = parse_lock_ttl(ttl)
        max_holders = parse_lock_max_holders(max_holders)

        lease = await atry_take(self._backend, lock_slots(key, max_holders), ttl, key=key, hooks=self._hooks)
        if lease is None:
            return None
        return AsyncLock(self._backend, key=key, ttl=ttl, max_holders=max_holders, lease=lease, hooks=self._hooks)

    def locked(
        self,
        *,
        ttl: Duration,
        key: str | None = None,
        timeout: Duration | None = None,
        max_holders: int = 1,
    ) -> AsyncDecorator:
        """Run every call of a function under a lock, as ``with locks.lock(...)`` around it.

        Args:
            ttl: as in lock.
            key: a str.format template over the arguments, such as ``"report:{report_id}"``; by
                default one lock for the function.
            timeout: as in lock.
            max_holders: as in lock: how many calls run at once.

        Returns:
            A decorator for a function of the side of the locks.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: ttl is not positive, timeout is negative, or max_holders is less than 1.

        Examples:
            >>> from pashe import AsyncLocks
            >>> from pashe.backends import AsyncMemoryBackend
            >>> locks = AsyncLocks(AsyncMemoryBackend())
            >>> @locks.locked(ttl=30, key="report:{report_id}")
            ... async def build(report_id: int) -> int:
            ...     return report_id
            >>> await build(1)
            1
        """
        ttl_seconds = parse_lock_ttl(ttl)
        timeout_seconds = parse_lock_timeout(timeout)
        max_holders = parse_lock_max_holders(max_holders)

        key_template = self._key_format.parse_key(key)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._key_format.shared_key(function, key_template)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                lock = AsyncLock(
                    self._backend,
                    key=keys.key(args, kwargs),
                    ttl=ttl_seconds,
                    timeout=timeout_seconds,
                    max_holders=max_holders,
                    hooks=self._hooks,
                )
                async with lock:
                    return await function(*args, **kwargs)

            return wrapper

        return decorator

    @override
    def __repr__(self) -> str:
        """Show the backend and the prefix of the locks."""
        backend = self._backend.backend
        return f"{type(self).__name__}({backend!r}, prefix={self._prefix!r})"
