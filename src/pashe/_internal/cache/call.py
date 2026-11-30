from __future__ import annotations

import enum
import time
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Self, final

from pashe._internal.keys import OWN
from pashe.hooks import CacheStatus, Hook, Outcome

if TYPE_CHECKING:
    from types import TracebackType

    from pashe.options import Stale


@final
@dataclass(slots=True)
class Call:
    # one call of a cached function, as it goes from the read to the store
    key: str
    tags: tuple[str, ...]
    now: float
    writes_at_start: int
    load_seconds: float = 0  # how long the function ran for it, a failed load included

    def restarted(self) -> Self:
        """The same call for a load apart from it, which times itself."""
        return replace(self, load_seconds=0)


@final
class CallReporter:
    # tells the hooks how every call of one cached function was answered
    __slots__ = ("_hooks", "_name", "_stale")

    def __init__(
        self,
        name: str,
        stale: Stale,
        *,
        hooks: Hook,
    ) -> None:
        self._name = name
        self._stale = stale
        self._hooks = hooks

    def report(
        self,
        key: str,
        tags: tuple[str, ...],
        status: CacheStatus,
        *,
        now: float,
        load_seconds: float = 0,
        stale_at: float | None = None,
    ) -> None:
        """``tags``: as stored, with the own tags of pashe, which an Outcome leaves out."""
        left = None if stale_at is None else stale_at - now
        outcome = Outcome(
            self._name,
            key,
            status,
            load_seconds,
            left,
            tags=tuple(tag for tag in tags if not tag.startswith(OWN)),
            stale_while_revalidate_seconds=self._stale.while_revalidate,
            stale_if_error_seconds=self._stale.if_error,
        )
        self._hooks.on_call(outcome)


@final
class WhenFull(enum.Enum):
    # what a load does when every place of Load.max_at_once is taken; REFUSE: a stale result answers
    WAIT = enum.auto()
    REFUSE = enum.auto()


@final
class Stopwatch:
    # The seconds the function ran for one call, a failed load included, as its Outcome reports:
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
