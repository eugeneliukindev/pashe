"""What both sides of a load share: what it does at a full limit, and how long it ran."""

from __future__ import annotations

import enum
import time
from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from types import TracebackType


@final
class WhenFull(enum.Enum):
    # what a load does when every place of Load.max_at_once is taken; REFUSE: a stale result answers
    WAIT = enum.auto()
    REFUSE = enum.auto()


@final
class Stopwatch:
    # The seconds the function ran for one call, a failed load included, as its CallEvent reports:
    # each with block around a load adds its time.
    __slots__ = ("_start", "seconds")

    def __init__(self) -> None:
        self.seconds: float = 0
        self._start: float = 0

    def __enter__(self) -> None:
        self._start = time.perf_counter()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.seconds += time.perf_counter() - self._start
