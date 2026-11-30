"""What a block changes for the calls inside it: no_cache and memo."""

from __future__ import annotations

import contextlib
import contextvars
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.cache.answer import Answer
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable

    from pashe._internal.cache.answer import NotFound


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


@contextlib.contextmanager
def memo() -> Generator[None]:
    """Answer the calls of one key in the block from the first one, with no second read of the backend.

    For one request that asks for the same data in several places: the result lives in memory
    until the block ends. It holds for every cache and cached function, in the thread or the task
    of the block and the tasks it starts. A set, a delete or a refresh of a key, and an invalidation,
    in the block, forget what it kept. A batch keeps and answers each item on its own.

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
    token = _MEMO.set(Memo())
    try:
        yield
    finally:
        _MEMO.reset(token)


@final
class Memo:
    # The answers a memo block keeps: of every cache, whose owner tells its keys from those of another.
    __slots__ = ("_answers",)

    def __init__(self) -> None:
        self._answers: dict[tuple[object, str], Answer[Any] | NotFound] = {}

    def get(self, owner: object, key: str) -> Answer[Any] | NotFound | None:
        return self._answers.get((owner, key))

    def keep(
        self,
        owner: object,
        key: str,
        answer: Answer[Any] | NotFound,
    ) -> None:
        """Keep answer as the calls after it get it: from the memo, so a hit with no load."""
        self._answers[owner, key] = (
            answer._replace(status=CacheStatus.HIT, load_seconds=0) if isinstance(answer, Answer) else answer
        )

    def forget(self, owner: object, key: str) -> None:
        self._answers.pop((owner, key), None)

    def clear(self) -> None:
        self._answers.clear()


_MEMO: Final = contextvars.ContextVar[Memo | None]("pashe_memo", default=None)


def active_memo() -> Memo | None:
    """The memo block the context runs in; None outside one."""
    return _MEMO.get()


def forget_answers(owner: object, keys: Iterable[str]) -> None:
    """Drop what the memo block around keeps of keys, as they change."""
    memo_block = _MEMO.get()
    if memo_block is not None:
        for key in keys:
            memo_block.forget(owner, key)


def forget_every_answer() -> None:
    """Drop all the memo block around keeps: an invalidation of a tag names no keys."""
    memo_block = _MEMO.get()
    if memo_block is not None:
        memo_block.clear()
