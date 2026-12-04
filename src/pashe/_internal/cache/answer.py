"""What a call is answered with, what it may be answered with later, and how the hooks and recorded_calls hear of it."""

from __future__ import annotations

import contextlib
import contextvars
import enum
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.keys.layout import OWN
from pashe.errors import NotFoundError
from pashe.hooks import CacheStatus, CallEvent

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

    from pashe._internal.cache.entry import StoredEntry
    from pashe._internal.hooks import Hooks
    from pashe._internal.keys.entry_key import EntryKey
    from pashe.options import Stale

# a context variable, so that the threads a request starts, such as of a sync endpoint, record into it too
_RECORDED: Final = contextvars.ContextVar[list[CallEvent] | None]("pashe_recorded_calls", default=None)


@final
class StaleWindow(enum.Flag):
    # the windows of Stale a stale result is inside; none is 0
    IF_ERROR = enum.auto()
    IF_SLOW = enum.auto()


@final
@dataclass(slots=True, kw_only=True)  # not frozen: made on every read, and frozen takes twice as long to make
class Answer[R]:
    result: R
    status: CacheStatus
    answered_at: float
    load_seconds: float = 0
    stale_at: float | None = None
    stored_load_seconds: float = 0


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class NotFoundAnswer:
    # the answer of an entry that stores a "not found": it has no result; key: with the prefix of the cache
    key: str

    @property
    def status(self) -> CacheStatus:
        return CacheStatus.NOT_FOUND

    @property
    def load_seconds(self) -> float:
        return 0


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Miss:
    # a call with no result: nothing answered a get, or the load failed
    load_seconds: float = 0

    @property
    def status(self) -> CacheStatus:
        return CacheStatus.MISS


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class StaleResult[R]:
    # a result past every window that answers on its own, for Stale.if_error and Stale.if_slow
    result: R
    stale_at: float
    load_seconds: float
    windows: StaleWindow

    def answer(
        self,
        status: CacheStatus,
        *,
        answered_at: float,
        load_seconds: float,
    ) -> Answer[R]:
        return Answer(
            result=self.result,
            status=status,
            answered_at=answered_at,
            load_seconds=load_seconds,
            stale_at=self.stale_at,
            stored_load_seconds=self.load_seconds,
        )

    def refused_answer(self, *, answered_at: float, load_seconds: float) -> Answer[R]:
        """What answers a load refused at a full limit: STALE_IF_SLOW in the window of if_slow, else STALE_IF_ERROR."""
        status = CacheStatus.STALE_IF_SLOW if StaleWindow.IF_SLOW in self.windows else CacheStatus.STALE_IF_ERROR
        return self.answer(status, answered_at=answered_at, load_seconds=load_seconds)


@final
@dataclass(slots=True, kw_only=True)  # not frozen: made on every read, and frozen takes twice as long to make
class CachedResult[R]:
    # what the cache has for a call
    answer: Answer[R] | NotFoundAnswer | None  # fresh, "not found", or stale while it refreshes
    stale: StaleResult[R] | None  # None when answer is set, when nothing is stored, or for a "not found"
    stored: StoredEntry  # what a load after it is set by
    last_write: object  # of the key by hand, before the read: another one since, and a load after it is old


@final
class CallReporter:
    __slots__ = ("_hooks", "_name", "_stale")

    def __init__(
        self,
        name: str,
        stale: Stale,
        *,
        hooks: Hooks,
    ) -> None:
        self._name = name
        self._stale = stale
        self._hooks = hooks

    def report(
        self,
        entry_key: EntryKey,
        answer: Answer[Any] | NotFoundAnswer | Miss,
    ) -> None:
        recording = _RECORDED.get()
        if self._hooks.empty and recording is None:
            return

        seconds_left = None
        if isinstance(answer, Answer) and answer.stale_at is not None:
            seconds_left = answer.stale_at - answer.answered_at
        if_error = self._stale.if_error
        event = CallEvent(
            self._name,
            entry_key.stored_key,
            answer.status,
            answer.load_seconds,
            seconds_left,
            tags=tuple(tag for tag in entry_key.tags if not tag.startswith(OWN)),
            stale_while_revalidate_seconds=self._stale.while_revalidate,
            stale_if_error_seconds=0 if if_error is None else if_error.stale_for,
        )

        if recording is not None:
            recording.append(event)
        self._hooks.on_call(event)


@contextlib.contextmanager
def recorded_calls() -> Generator[Sequence[CallEvent]]:
    """Collect the CallEvent of every cached call in the block, of every cache.

    A call outside the block costs a single lookup.

    Yields:
        The events of the calls, filled while the block runs.

    Examples:
        >>> from pashe import Cache, recorded_calls
        >>> from pashe.backends import MemoryBackend
        >>> cache = Cache(MemoryBackend())
        >>> @cache(ttl=60, key="user:{user_id}")
        ... def get_user(user_id: int) -> int:
        ...     return user_id
        >>> with recorded_calls() as events:
        ...     get_user(1), get_user(1)
        (1, 1)
        >>> [event.status.value for event in events]
        ['miss', 'hit']
    """
    events: list[CallEvent] = []
    token = _RECORDED.set(events)
    try:
        yield events
    finally:
        _RECORDED.reset(token)


def result_of[R](answer: Answer[R] | NotFoundAnswer) -> R:
    """The result, or NotFoundError."""
    if isinstance(answer, NotFoundAnswer):
        raise NotFoundError(answer.key)
    return answer.result
