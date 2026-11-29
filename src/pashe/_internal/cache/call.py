from __future__ import annotations

import contextlib
import contextvars
import time
from typing import TYPE_CHECKING, Final, NamedTuple, Self, final

from pashe._internal.keys import OWN
from pashe.hooks import CacheStatus, Hook, Outcome

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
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


type Memo = dict[tuple[object, str], Answer]  # the answers of a memo block, by the storage and the key of each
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
class Call(NamedTuple):
    # one call of a cached function, as it goes from the read to the store
    key: str
    tags: tuple[str, ...]
    changes_at_start: int  # the sets and deletes by hand of its function cache when it started
    stopwatch: Stopwatch

    def restarted(self) -> Self:
        """The same call for a load apart from it, which times itself."""
        return self._replace(stopwatch=Stopwatch())


@final
class Answer(NamedTuple):
    result: object  # decoded as the return type
    status: CacheStatus
    load_seconds: float = 0
    stale_at: float | None = None  # when the result stops being fresh; None if it was not kept
    stored_load_seconds: float = 0  # how long the load of a stored result took

    @classmethod
    def of(
        cls,
        stored: Stored,
        status: CacheStatus,
        load_seconds: float = 0,
    ) -> Self:
        return cls(stored.result, status, load_seconds, stored.entry.stale_at, stored.entry.load_seconds)


@final
class CallReporter:
    # tells the hooks how every call of one cached function was answered
    __slots__ = ("_clock", "_function_name", "_hooks", "_stale")

    def __init__(
        self,
        function_name: str,
        stale: Stale,
        *,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._function_name = function_name  # qualified
        self._stale = stale
        self._hooks = hooks
        self._clock = clock

    def report(
        self,
        key: str,
        tags: tuple[str, ...],
        status: CacheStatus,
        *,
        load_seconds: float = 0,
        stale_at: float | None = None,
    ) -> None:
        """``tags``: as stored, with the own tags of pashe, which an Outcome leaves out."""
        left = None if stale_at is None else stale_at - self._clock()
        outcome = Outcome(
            self._function_name,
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
