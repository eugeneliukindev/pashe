from __future__ import annotations

import asyncio
import contextvars
from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.loads import WhenFull
from pashe.errors import LoadTimeoutError, OverloadedError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Coroutine, Hashable

    from pashe._internal.cache.loads import Stopwatch
    from pashe.options import Load


@final
class AsyncSharedLoads:
    __slots__ = ("_loads",)

    def __init__(self) -> None:
        # None: a load no caller waits for yet; the first waiter makes the future, as most loads have none
        self._loads: dict[Hashable, asyncio.Future[Any] | None] = {}

    async def share[**P, T](
        self,
        key: Hashable,
        run: Callable[P, Awaitable[T]],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> T:
        while key in self._loads:
            load = self._loads[key]
            if load is None:
                load = asyncio.get_running_loop().create_future()
                self._loads[key] = load
            try:
                shared: T = await asyncio.shield(load)
            except _LeaderLeft:
                # the leader was cancelled: load, or wait for the one that does
                continue
            return shared

        self._loads[key] = None
        try:
            result = await run(*args, **kwargs)
        except asyncio.CancelledError:
            _fail(self._loads.pop(key), _LeaderLeft())
            raise
        except BaseException as error:
            _fail(self._loads.pop(key), error)
            raise

        load = self._loads.pop(key)
        if load is not None:
            load.set_result(result)
        return result


@final
class AsyncLoadLimit:
    # How many loads of one function run at once, and how long each may take.
    __slots__ = ("_held", "_semaphore", "_timeout_seconds")

    def __init__(self, load: Load) -> None:
        self._semaphore = asyncio.Semaphore(load.max_at_once) if load.max_at_once > 0 else None
        self._timeout_seconds = load.timeout
        # whether the task loads in a place already: a function that calls itself waits for no second one
        self._held = contextvars.ContextVar(f"pashe_place_{id(self)}", default=False)

    async def run[T](
        self,
        load: Callable[[], Awaitable[T]],
        stopwatch: Stopwatch,
        *,
        key: str,
        when_full: WhenFull,
    ) -> T:
        """The result of load, which stopwatch times, in a place of the limit.

        OverloadedError when every place is taken and when_full refuses to wait; past the timeout,
        which counts the wait too, load is cancelled, as LoadTimeoutError of key.
        """
        deadline = asyncio.timeout(self._timeout_seconds or None)
        try:
            async with deadline:
                if self._semaphore is None or self._held.get():
                    with stopwatch:
                        return await load()

                if when_full is WhenFull.REFUSE and self._semaphore.locked():
                    raise OverloadedError
                async with self._semaphore:
                    token = self._held.set(True)
                    try:  # noqa: WPS505 - the deadline holds the wait for a place and the load in it
                        with stopwatch:
                            return await load()
                    finally:
                        self._held.reset(token)
        except TimeoutError as error:
            # a TimeoutError of load itself
            if not deadline.expired():
                raise
            raise LoadTimeoutError(key, self._timeout_seconds) from error


@final
class AsyncBackgroundTasks:
    __slots__ = ("_stopped", "_tasks")

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[Any]] = set()
        self._stopped = False

    def add_task[**P, T](
        self,
        work: Callable[P, Coroutine[Any, Any, T]],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> asyncio.Task[T] | None:
        if self._stopped:
            return None
        task = asyncio.create_task(work(*args, **kwargs))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def aclose(self) -> None:
        self._stopped = True
        await asyncio.gather(*self._tasks, return_exceptions=True)


class _LeaderLeft(Exception):  # noqa: N818 - not an error: tells a waiter to load itself
    """The caller that loaded was cancelled: a caller that waited for it loads instead."""


def _fail(load: asyncio.Future[Any] | None, error: BaseException) -> None:
    """None: no caller waited for the load."""
    if load is None:
        return
    load.set_exception(error)
    # retrieved, so a shared load nobody waited for logs no "never retrieved"
    load.exception()
