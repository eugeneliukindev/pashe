from __future__ import annotations

import contextlib
import contextvars
import threading
from concurrent import futures
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, final

from pashe._internal.backoff import Backoff, Retries
from pashe._internal.checks import is_async
from pashe.errors import InvalidOptionsError, OverloadedError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Hashable

_THREAD_PREFIX: Final = "pashe"


class Decorator(Protocol):
    """A decorator of a ``def`` function that keeps its signature, as locked, limited and invalidates return."""

    def __call__[**P, R](self, function: Callable[P, R], /) -> Callable[P, R]:
        """Return function, run as the decorator says."""
        ...


@final
class SharedLoads:
    __slots__ = ("_loads", "_lock")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loads: dict[Hashable, _SharedLoad[Any]] = {}

    def share[T](self, key: Hashable, run: Callable[[], T]) -> T:
        with self._lock:
            load: _SharedLoad[T] | None = self._loads.get(key)
            leading = load is None
            if load is None:
                load = _SharedLoad()
                self._loads[key] = load
        if not leading:
            return load.wait()  # what run returned; raises what it raised
        try:
            load.result = run()
        except BaseException as error:
            load.error = error
            raise
        else:
            return load.result
        finally:
            with self._lock:
                self._loads.pop(key)
            load.done.release()


@final
class LoadLimit:
    __slots__ = ("_held", "_semaphore")

    def __init__(self, limit: int) -> None:
        self._semaphore = threading.BoundedSemaphore(limit) if limit > 0 else None
        # whether the thread loads in a slot already: a function that calls itself waits for no second one
        self._held = contextvars.ContextVar(f"pashe_slot_{id(self)}", default=False)

    @contextlib.contextmanager
    def slot(self, *, wait: bool) -> Generator[None]:
        """A slot of the limit to load in.

        With no limit, or inside a load of the same slots, it does nothing; with every slot
        taken, it waits, or raises OverloadedError if not wait.
        """
        if self._semaphore is None or self._held.get():
            yield
            return
        if not self._semaphore.acquire(blocking=wait):
            raise OverloadedError
        token = self._held.set(True)
        try:
            yield
        finally:
            self._held.reset(token)
            self._semaphore.release()


@final
class BackgroundTasks:
    __slots__ = ("_executor", "_lock", "_stopped")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: futures.ThreadPoolExecutor | None = None
        self._stopped = False

    def add_task[**P, T](
        self,
        work: Callable[P, T],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> futures.Future[T] | None:
        with self._lock:
            if self._stopped:
                return None
            if self._executor is None:
                self._executor = futures.ThreadPoolExecutor(thread_name_prefix=_THREAD_PREFIX)
            return self._executor.submit(work, *args, **kwargs)

    def close(self) -> None:
        with self._lock:
            self._stopped = True
            executor = self._executor
        if executor is not None:
            executor.shutdown(wait=True)


@final
class Follower[T]:
    """Hands every item of a stream to on_item in a thread of its own, until stopped.

    A failure of on_item, or of the stream, goes to on_failure; after one of the stream, it opens
    the stream again, ever less often while it keeps failing. A stream that ends has nothing more to
    tell, and the thread ends with it. The thread checks whether it is stopped between items, so
    stop waits as long as the stream takes to yield one: an InvalidationBus yields at least once a second.
    """

    __slots__ = ("_failure", "_on_failure", "_on_item", "_open_stream", "_stopped", "_thread")

    def __init__(
        self,
        open_stream: Callable[[], Generator[T]],
        on_item: Callable[[T], None],
        on_failure: Callable[[Exception], None],
    ) -> None:
        self._open_stream = open_stream
        self._on_item = on_item
        self._on_failure = on_failure
        self._stopped = threading.Event()  # also wakes the wait before a restart
        self._thread: threading.Thread | None = None
        self._failure: Exception | None = None  # what failed on_failure itself, raised by stop

    def start(self) -> None:
        """Start following; it runs in a daemon thread, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        stream = self._open_stream()
        self._thread = threading.Thread(
            target=self._follow_reporting, args=(stream,), name=f"{_THREAD_PREFIX}-follower", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop following and close the stream; a follower not started has nothing to stop.

        Raises:
            Exception: on_failure itself failed, which ended the thread: nobody else heard of it.
        """
        self._stopped.set()
        if self._thread is not None:
            self._thread.join()
        if self._failure is not None:
            raise self._failure

    def _follow_reporting(self, stream: Generator[T] | None) -> None:
        try:
            self._follow(stream)
        except Exception as error:  # noqa: BLE001 - not dropped: stop raises it, as the async follower does
            self._failure = error

    def _follow(self, stream: Generator[T] | None) -> None:
        """None: open the stream again first."""
        restarts = Retries(Backoff())  # a stream that keeps failing, such as of a bug, opens ever less often
        while not self._stopped.is_set():
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._open_stream()
                with contextlib.closing(stream) as opened:  # closed however reading ends
                    for item in opened:
                        if self._stopped.is_set():
                            return
                        try:  # noqa: WPS505 - a failure of on_item goes to on_failure, and the stream goes on
                            self._on_item(item)
                        except Exception as error:  # noqa: BLE001 - a thread has no caller: on_failure tells it
                            self._on_failure(error)
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - as above; the stream opens again
                stream = None
                self._on_failure(error)
                self._stopped.wait(restarts.next_delay())


def validate_sync(
    function: Callable[..., object],
    action: Literal["decorate", "cache"],
    owner: object,
) -> None:
    """``owner``: the cache, the locks or the limiter whose decorator takes function; the error names its async twin."""
    if is_async(function):
        twin = f"Async{type(owner).__name__}"
        msg = f"{getattr(function, '__qualname__', function)} is async: {action} it with {twin}"
        raise TypeError(msg)


def shield[T](value: T) -> T:
    return value


def check_load_timeout(timeout_seconds: float) -> None:
    """A thread cannot be stopped from outside it: a def load runs to its end, so Load.timeout is refused."""
    if timeout_seconds:
        msg = f"Load.timeout is {timeout_seconds:g}: a def load cannot be stopped in its thread; AsyncCache cancels its loads"
        raise InvalidOptionsError(msg)


def load_within[T](timeout_seconds: float, load: Callable[[], T], key: str) -> T:  # noqa: ARG001 - the call of the async side
    """Load called: check_load_timeout refused any Load.timeout of this side, and key names no error."""
    return load()


@final
class _SharedLoad[T]:
    # the load of a leader its waiters take: lighter than a Future, which makes a Condition per load
    __slots__ = ("done", "error", "result")

    result: T  # set by the leader before it releases done, unless it raised

    def __init__(self) -> None:
        self.done = threading.Lock()
        self.done.acquire()  # held until the leader finished
        self.error: BaseException | None = None

    def wait(self) -> T:
        self.done.acquire()  # once the leader released it
        self.done.release()  # for the other waiters
        if self.error is not None:
            raise self.error
        return self.result
