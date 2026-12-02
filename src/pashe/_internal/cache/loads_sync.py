from __future__ import annotations

import contextvars
import threading
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.cache.loads_base import WhenFull
from pashe.errors import LoadLimitError

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable

    from pashe._internal.cache.loads_base import Stopwatch
    from pashe.options import Load

# the limits whose place the task loads in already: a function that calls itself waits for no second one; one for
# every limit, as a context variable is never freed
_HELD: Final = contextvars.ContextVar[frozenset[object]]("pashe_held_places", default=frozenset())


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
            load.finished.release()


@final
class LoadLimit:
    # How many loads of one function run at once.
    __slots__ = ("_semaphore",)

    def __init__(self, load: Load) -> None:
        """Its timeout is none: the cache refused any other on this side."""
        self._semaphore = threading.BoundedSemaphore(load.max_at_once) if load.max_at_once > 0 else None
        # whether the thread loads in a place already: a function that calls itself waits for no second one

    def run[T](
        self,
        load: Callable[[], T],
        stopwatch: Stopwatch,
        *,
        key: str,  # noqa: ARG002 - the call of the async side: no load times out here
        when_full: WhenFull,
    ) -> T:
        """The result of load, which stopwatch times, in a place of the limit.

        LoadLimitError when every place is taken and when_full refuses to wait.
        """
        if self._semaphore is None or self in _HELD.get():
            with stopwatch:
                return load()

        if not self._semaphore.acquire(blocking=when_full is WhenFull.WAIT):
            raise LoadLimitError
        token = _HELD.set(_HELD.get() | {self})
        try:
            with stopwatch:
                return load()
        finally:
            _HELD.reset(token)
            self._semaphore.release()


@final
class _SharedLoad[T]:
    # the load of a leader its waiters take: lighter than a Future, which makes a Condition per load
    __slots__ = ("error", "finished", "result")

    result: T

    def __init__(self) -> None:
        self.finished = threading.Lock()
        self.finished.acquire()
        self.error: BaseException | None = None

    def wait(self) -> T:
        self.finished.acquire()
        self.finished.release()
        if self.error is not None:
            raise self.error
        return self.result
