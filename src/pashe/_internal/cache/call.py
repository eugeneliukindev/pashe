from __future__ import annotations

import contextlib
import contextvars
import enum
import time
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, NamedTuple, Self, final

from pashe._internal.keys import OWN
from pashe.hooks import CacheStatus, Hook, Outcome

if TYPE_CHECKING:
    from collections.abc import Generator
    from types import TracebackType

    from pashe._internal.cache.entry import Stored
    from pashe.options import Stale


_NO_CACHE: Final = contextvars.ContextVar("pashe_no_cache", default=False)


@contextlib.contextmanager
def no_cache() -> Generator[None]:
    """Answer no call from a stored result in the block: every cached call loads, and stores what it loaded.

    It holds for every cache, in the thread or the task of the block, as ``Cache-Control:
    no-cache`` of a request does. The calls after the block get the result stored in it; get
    of a cached function returns None in it.

    Examples:
        >>> import pashe
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> cache, loads = Cache(MemoryBackend()), []
        >>> @cache(ttl=60)
        ... def get_user(user_id: int) -> int:
        ...     loads.append(user_id)
        ...     return user_id
        >>> get_user(1), get_user(1)
        (1, 1)
        >>> with pashe.no_cache():
        ...     get_user(1)
        1
        >>> len(loads)
        2
    """
    token = _NO_CACHE.set(True)
    try:
        yield
    finally:
        _NO_CACHE.reset(token)


def in_no_cache() -> bool:
    """Whether the context runs inside no_cache."""
    return _NO_CACHE.get()


type Memo = dict[tuple[object, str], Answer]
_MEMO: Final = contextvars.ContextVar[Memo | None]("pashe_memo", default=None)


@contextlib.contextmanager
def memo() -> Generator[None]:
    """Answer the calls of one key in the block from the first one, with no second read of the backend.

    For one request that asks for the same data in several places: the result lives in memory
    until the block ends. It holds for every cache and cached function, in the thread or the task
    of the block and the tasks it starts. A set, a delete or a refresh of a key, and an invalidation,
    in the block, forget what it kept. A batch reads the backend as it does outside.

    Examples:
        >>> import pashe
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> cache = Cache(MemoryBackend())
        >>> @cache(ttl=60)
        ... def get_user(user_id: int) -> int:
        ...     return user_id
        >>> with pashe.memo():
        ...     get_user(1), get_user(1)
        (1, 1)
    """
    token = _MEMO.set({})
    try:
        yield
    finally:
        _MEMO.reset(token)


def active_memo() -> Memo | None:
    """The answers of the memo block the context runs in; None outside one."""
    return _MEMO.get()


@final
@dataclass(slots=True)
class Call:
    # one call of a cached function, as it goes from the read to the store
    key: str
    tags: tuple[str, ...]
    now: float
    changes_at_start: int
    load_seconds: float = 0  # how long the function ran for it, a failed load included

    def restarted(self) -> Self:
        """The same call for a load apart from it, which times itself."""
        return replace(self, load_seconds=0)


@final
class Answer(NamedTuple):
    result: object
    status: CacheStatus
    answered_at: float
    load_seconds: float = 0
    stale_at: float | None = None
    stored_load_seconds: float = 0

    @classmethod
    def of(
        cls,
        stored: Stored,
        status: CacheStatus,
        *,
        answered_at: float,
        load_seconds: float = 0,
    ) -> Self:
        return cls(stored.result, status, answered_at, load_seconds, stored.entry.stale_at, stored.entry.load_seconds)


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
