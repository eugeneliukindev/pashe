"""What a call is answered with, what it may be answered with later, and how the hooks hear of it."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, final

from pashe._internal.layout import OWN
from pashe.errors import NotFoundError
from pashe.hooks import CacheStatus, Outcome

if TYPE_CHECKING:
    from pashe._internal.cache.entry import StoredEntry
    from pashe._internal.hooks import Hooks
    from pashe._internal.keys.function import EntryKey
    from pashe.options import Stale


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
class NotFound:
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


@final
@dataclass(slots=True, kw_only=True)  # not frozen: made on every read, and frozen takes twice as long to make
class CachedResult[R]:
    # what the cache has for a call
    answer: Answer[R] | NotFound | None  # fresh, "not found", or stale while it refreshes
    stale: StaleResult[R] | None  # None when answer is set, when nothing is stored, or for a "not found"
    stored: StoredEntry  # what a load after it is set by
    last_write: object  # of the key by hand, before the read: another one since, and a load after it is old


@final
class CallReporter:
    # tells the hooks how every call of one cached function was answered
    __slots__ = ("_hooks", "_key_prefix", "_name", "_stale")

    def __init__(
        self,
        name: str,
        stale: Stale,
        *,
        hooks: Hooks,
        key_prefix: str,
    ) -> None:
        """``key_prefix``: of the cache: the hooks see the keys as the backend stores them."""
        self._name = name
        self._stale = stale
        self._hooks = hooks
        self._key_prefix = key_prefix

    def report(
        self,
        entry_key: EntryKey,
        answer: Answer[Any] | NotFound | Miss,
    ) -> None:
        if self._hooks.empty:
            return
        seconds_left = None
        if isinstance(answer, Answer) and answer.stale_at is not None:
            seconds_left = answer.stale_at - answer.answered_at
        if_error = self._stale.if_error
        # an Outcome leaves the own tags of pashe out
        outcome = Outcome(
            self._name,
            self._key_prefix + entry_key.key,
            answer.status,
            answer.load_seconds,
            seconds_left,
            tags=tuple(tag for tag in entry_key.tags if not tag.startswith(OWN)),
            stale_while_revalidate_seconds=self._stale.while_revalidate,
            stale_if_error_seconds=0 if if_error is None else if_error.stale_for,
        )
        self._hooks.on_call(outcome)


def result_of[R](answer: Answer[R] | NotFound) -> R:
    """The result, or NotFoundError."""
    if isinstance(answer, NotFound):
        raise NotFoundError(answer.key)
    return answer.result
