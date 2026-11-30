from __future__ import annotations

import asyncio
import contextlib
import contextvars
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, final

from pashe._internal.backoff import Backoff, Retries
from pashe._internal.cache.call import WhenFull
from pashe._internal.checks import is_async
from pashe.errors import LoadTimeoutError, OverloadedError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Coroutine, Hashable

    from pashe._internal.cache.call import Stopwatch
    from pashe.options import Load

ashield: Final = asyncio.shield


class AsyncDecorator(Protocol):
    """A decorator of an ``async def`` function that keeps its signature, as locked, limited and invalidates return."""

    def __call__[**P, R](self, function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
        """Return function, run as the decorator says."""
        ...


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


@final
class AsyncFollower[T]:
    """Hands every item of a stream to on_item in a task of its own, until stopped.

    A failure of on_item, or of the stream, goes to on_failure; after one of the stream, it opens
    the stream again. A stream that ends has nothing more to tell, and the task ends with it.
    """

    __slots__ = ("_on_failure", "_on_item", "_open_stream", "_task")

    def __init__(
        self,
        open_stream: Callable[[], AsyncGenerator[T]],
        on_item: Callable[[T], Awaitable[None]],
        on_failure: Callable[[Exception], Awaitable[None]],
    ) -> None:
        self._open_stream = open_stream
        self._on_item = on_item
        self._on_failure = on_failure
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        """Start following; it runs in a task of the running loop, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        self._task = asyncio.create_task(self._follow(self._open_stream()))

    async def stop(self) -> None:
        """Stop following and close the stream; a follower not started has nothing to stop.

        Raises:
            Exception: on_failure itself failed, which ended the task: nobody else heard of it.
        """
        if self._task is None:
            return
        self._task.cancel()
        await asyncio.wait({self._task})
        failure = None if self._task.cancelled() else self._task.exception()
        if failure is not None:
            raise failure

    async def _follow(self, stream: AsyncGenerator[T] | None) -> None:
        """None: open the stream again first."""
        restarts = Retries(Backoff())
        while True:
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._open_stream()
                async with contextlib.aclosing(stream) as opened:
                    async for item in opened:
                        try:  # noqa: WPS505 - a failure of on_item goes to on_failure, and the stream goes on
                            await self._on_item(item)
                        except Exception as error:  # noqa: BLE001 - a task has no caller: on_failure tells it
                            await self._on_failure(error)
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - as above; the stream opens again
                stream = None
                await self._on_failure(error)
                await asyncio.sleep(restarts.next_delay())


def validate_async(
    function: Callable[..., object],
    action: Literal["decorate", "cache"],
    owner: object,
) -> None:
    """``owner``: the cache, the locks or the limiter whose decorator takes function; the error names its sync twin."""
    if not is_async(function):
        twin = type(owner).__name__.removeprefix("Async")
        msg = f"{getattr(function, '__qualname__', function)} is not async: {action} it with {twin}"
        raise TypeError(msg)


def acheck_load_timeout(timeout_seconds: float) -> None:
    """Every Load.timeout works on this side: a task past it is cancelled."""


class _LeaderLeft(Exception):  # noqa: N818 - not an error: tells a waiter to load itself
    """The caller that loaded was cancelled: a caller that waited for it loads instead."""


def _fail(load: asyncio.Future[Any] | None, error: BaseException) -> None:
    """None: no caller waited for the load."""
    if load is None:
        return
    load.set_exception(error)
    # retrieved, so a shared load nobody waited for logs no "never retrieved"
    load.exception()
