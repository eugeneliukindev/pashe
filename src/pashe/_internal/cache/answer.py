"""What a call is answered with, and what it may be answered with later."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, final

from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from pashe._internal.cache.entry import Lookup


@final
class Answer[R](NamedTuple):
    result: R
    status: CacheStatus
    answered_at: float
    load_seconds: float = 0
    stale_at: float | None = None
    stored_load_seconds: float = 0


@final
class NotFound(NamedTuple):
    # the answer of an entry that keeps a "not found": it has no result
    answered_at: float

    @property
    def status(self) -> CacheStatus:
        return CacheStatus.NOT_FOUND

    @property
    def load_seconds(self) -> float:
        return 0


@final
class Missed(NamedTuple):
    # a call with no result: nothing answered a get, or the load failed
    answered_at: float
    load_seconds: float = 0

    @property
    def status(self) -> CacheStatus:
        return CacheStatus.MISS


@final
class Expired[R](NamedTuple):
    # a result past every window that answers, kept for Stale.if_error and Stale.if_slow
    result: R
    stale_at: float
    load_seconds: float

    def answer(
        self,
        status: CacheStatus,
        *,
        answered_at: float,
        load_seconds: float,
    ) -> Answer[R]:
        return Answer(self.result, status, answered_at, load_seconds, self.stale_at, self.load_seconds)


@final
class Found[R](NamedTuple):
    answer: Answer[R] | NotFound | None  # fresh, "not found", or stale while it revalidates
    expired: Expired[R] | None  # None when answer is set, when nothing is stored, or for a "not found"
    lookup: Lookup  # what a keep after it stores under: opaque to the caller
