from __future__ import annotations

import asyncio
import enum
import functools
from typing import TYPE_CHECKING, final

from pashe._internal.keys.layout import KeyPrefix
from pashe.errors import BackendError
from pashe.hooks import ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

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

        task = self._background.spawn(self._load_and_release, load, [lease], timeout_seconds=self._refresh_timeout)
        if task is None:
            await lease.release()
        else:
            self._on_done(key, task)

    async def start_many[T](self, keys: Sequence[str], load: Callable[[Sequence[int]], Awaitable[T]]) -> None:
        """Refresh in the background, in one load, the keys no other call refreshes already; the call answers at once.

        ``load``: of the positions in keys whose lock this refresh holds.
        """
        held = await self._acquire_many(keys, when_unavailable=_WhenUnavailable.SKIP)
        if not held:
            return

        positions = list(held)
        leases = [lease for lease in held.values() if lease is not None]
        task = self._background.spawn(
            self._load_and_release, lambda: load(positions), leases, timeout_seconds=self._refresh_timeout
        )
        if task is None:
            for lease in leases:
                await lease.release()  # noqa: WPS476 - each lock its own call
        else:
            self._on_done("", task)

    async def start_many_and_wait[T](
        self,
        keys: Sequence[str],
        load: Callable[[Sequence[int]], Awaitable[T]],
        *,
        slow_after: float,
    ) -> T | None:
        """The load of the keys no other call refreshes already, if it ends within slow_after.

        ``load``: of the positions in keys it loads. None when it is slower or every key is
        refreshed already, and the stale results answer; a slower load goes on in the background.
        """
        held = await self._acquire_many(keys, when_unavailable=_WhenUnavailable.LOAD)
        if not held:
            return None

        positions = list(held)
        leases = [lease for lease in held.values() if lease is not None]
        return await self._wait_for("", lambda: load(positions), leases, slow_after=slow_after)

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
        leases = [] if isinstance(acquired, _NotAcquired) else [acquired]

        return await self._wait_for(key, load, leases, slow_after=slow_after)

    async def _wait_for[T](
        self,
        key: str,
        load: Callable[[], Awaitable[T]],
        leases: list[AsyncLease],
        *,
        slow_after: float,
    ) -> T | None:
        """Run load in the background and wait for it slow_after at most: None when it is slower."""
        task = self._background.spawn(self._load_and_release, load, leases, timeout_seconds=self._refresh_timeout)
        if task is None:
            return await self._load_and_release(load, leases, timeout_seconds=None)

        read = False
        try:
            await asyncio.wait({task}, timeout=slow_after)
            read = task.done()
        finally:
            if not read:
                self._on_done(key, task)

        return task.result() if read else None

    async def _acquire_many(
        self,
        keys: Sequence[str],
        *,
        when_unavailable: _WhenUnavailable,
    ) -> dict[int, AsyncLease | None]:
        """The locks of the refreshes of keys, by their position, the busy ones left out.

        A key whose lock the failing backend could not give is left out too, or loaded with no lock, as None.
        """
        held: dict[int, AsyncLease | None] = {}
        for position, key in enumerate(keys):
            acquired = await self._acquire(key)  # noqa: WPS476 - each lock in turn: a set of locks is no one call
            if acquired is _NotAcquired.BUSY:
                continue
            if isinstance(acquired, _NotAcquired):
                if when_unavailable is _WhenUnavailable.LOAD:
                    held[position] = None
                continue
            held[position] = acquired
        return held

    async def _acquire(self, key: str) -> AsyncLease | _NotAcquired:
        """The lock of the refresh of key: held as long as a load apart may take, so a slow load still stores."""
        try:
            lease = await self._leases.try_acquire((KeyPrefix.REFRESH_LOCK + key,), self._refresh_timeout, key=key)
        except BackendError as error:
            self._hooks.on_error(ErrorEvent(Operation.REFRESH_LOCK, key, error))
            return _NotAcquired.UNAVAILABLE
        return _NotAcquired.BUSY if lease is None else lease

    async def _load_and_release[T](
        self,
        load: Callable[[], Awaitable[T]],
        leases: list[AsyncLease],
        *,
        timeout_seconds: float | None,
    ) -> T:
        try:
            # A background load must not outlive its lock; a thread cannot be interrupted, so the sync side waits.
            async with asyncio.timeout(timeout_seconds):
                return await load()
        finally:
            for lease in leases:
                await lease.release()  # noqa: WPS476 - each lock its own call

    def _on_done[T](self, key: str, task: asyncio.Task[T]) -> None:
        """Let task go on with nobody to wait for it: the hooks hear of its error, which no call gets."""
        task.add_done_callback(functools.partial(self._report_unread, key))

    def _report_unread[T](self, key: str, task: asyncio.Task[T]) -> None:
        if task.cancelled():
            return

        error = task.exception()
        if isinstance(error, Exception):
            self._hooks.on_error(ErrorEvent(Operation.REFRESH, key, error))


@final
class _WhenUnavailable(enum.Enum):
    # what a refresh of many keys does with a key whose lock the failing backend could not give
    SKIP = enum.auto()  # leaves it out: nobody waits for it
    LOAD = enum.auto()  # loads it with no lock: a call waits for its answer


@final
class _NotAcquired(enum.Enum):
    # why the lock of a refresh is not held; UNAVAILABLE: the backend failed
    BUSY = enum.auto()
    UNAVAILABLE = enum.auto()
