from __future__ import annotations

import enum
import time
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Self, final

from pashe._internal.cache.answer import Answer
from pashe._internal.layout import OWN
from pashe.hooks import Outcome

if TYPE_CHECKING:
    from types import TracebackType

    from pashe._internal.cache.answer import Missed, NotFound
    from pashe._internal.hooks import Hooks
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
    __slots__ = ("_hooks", "_key_prefix", "_name", "_silent", "_stale")

    def __init__(
        self,
        name: str,
        stale: Stale,
        *,
        hooks: Hooks,
        key_prefix: str,
    ) -> None:
        """``key_prefix``: of the cache: the hooks see the keys as the backend keeps them."""
        self._name = name
        self._stale = stale
        self._hooks = hooks
        self._key_prefix = key_prefix

        self._silent = hooks.empty

    def report(
        self,
        key: str,
        tags: tuple[str, ...],
        answer: Answer[Any] | NotFound | Missed,
    ) -> None:
        """``tags``: as stored, with the own tags of pashe, which an Outcome leaves out."""
        if self._silent:
            return
        stale_at = answer.stale_at if isinstance(answer, Answer) else None
        outcome = Outcome(
            self._name,
            self._key_prefix + key,
            answer.status,
            answer.load_seconds,
            None if stale_at is None else stale_at - answer.answered_at,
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
