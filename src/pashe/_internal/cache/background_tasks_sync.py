"""The tasks a cache runs apart from the calls that start them: by hand for each side, as asyncio and threads differ."""

from __future__ import annotations

import threading
from concurrent import futures
from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from collections.abc import Callable


@final
class BackgroundTasks:
    __slots__ = ("_closed", "_executor", "_lock")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: futures.ThreadPoolExecutor | None = None
        self._closed = False

    def spawn[**P, T](
        self,
        work: Callable[P, T],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> futures.Future[T] | None:
        with self._lock:
            if self._closed:
                return None

            if self._executor is None:
                self._executor = futures.ThreadPoolExecutor(thread_name_prefix="pashe")
            return self._executor.submit(work, *args, **kwargs)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            executor = self._executor

        if executor is not None:
            executor.shutdown(wait=True)
