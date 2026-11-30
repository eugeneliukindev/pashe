from __future__ import annotations

import contextvars
import threading
from concurrent import futures
from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.loads import WhenFull
from pashe.errors import OverloadedError

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable

    from pashe._internal.cache.loads import Stopwatch
    from pashe.options import Load


@final
class SharedLoads:
    __slots__ = ("_loads", "_lock")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loads: dict[Hashable, _SharedLoad[Any]] = {}

    def share[**P, T](
        self,
        key: Hashable,
        run: Callable[P, T],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> T:
        with self._lock:
            load: _SharedLoad[T] | None = self._loads.get(key)
            leading = load is None
            if load is None:
                load = _SharedLoad()
                self._loads[key] = load
        if not leading:
            return load.wait()
        try:
            load.result = run(*args, **kwargs)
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
    # How many loads of one function run at once.
    __slots__ = ("_held", "_semaphore")

    def __init__(self, load: Load) -> None:
        """Its timeout is none: the cache refused any other on this side."""
        self._semaphore = threading.BoundedSemaphore(load.max_at_once) if load.max_at_once > 0 else None
        # whether the thread loads in a place already: a function that calls itself waits for no second one
        self._held = contextvars.ContextVar(f"pashe_place_{id(self)}", default=False)

    def run[T](
        self,
        load: Callable[[], T],
        stopwatch: Stopwatch,
        *,
        key: str,  # noqa: ARG002 - the call of the async side: no load times out here
        when_full: WhenFull,
    ) -> T:
        """The result of load, which stopwatch times, in a place of the limit.

        OverloadedError when every place is taken and when_full refuses to wait.
        """
        if self._semaphore is None or self._held.get():
            with stopwatch:
                return load()

        if not self._semaphore.acquire(blocking=when_full is WhenFull.WAIT):
            raise OverloadedError
        token = self._held.set(True)
        try:
            with stopwatch:
                return load()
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
                self._executor = futures.ThreadPoolExecutor(thread_name_prefix="pashe")
            return self._executor.submit(work, *args, **kwargs)

    def close(self) -> None:
        with self._lock:
            self._stopped = True
            executor = self._executor
        if executor is not None:
            executor.shutdown(wait=True)


@final
class _SharedLoad[T]:
    # the load of a leader its waiters take: lighter than a Future, which makes a Condition per load
    __slots__ = ("done", "error", "result")

    result: T

    def __init__(self) -> None:
        self.done = threading.Lock()
        self.done.acquire()
        self.error: BaseException | None = None

    def wait(self) -> T:
        self.done.acquire()
        self.done.release()
        if self.error is not None:
            raise self.error
        return self.result
