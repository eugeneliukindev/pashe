from __future__ import annotations

from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.answer import Answer
from pashe._internal.cache.context import active_memo, in_no_cache

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.answer import NotFound
    from pashe._internal.keys.function import EntryKey


@final
class AsyncChanges:
    # What changed in this process since a call of one function started: the writes by hand and the
    # invalidations. What was loaded or remembered before one is old.
    __slots__ = ("_clock", "_storage", "writes")

    def __init__(self, storage: AsyncStorage, *, clock: Callable[[], float]) -> None:
        self._storage = storage
        self._clock = clock

        # the sets and deletes by hand
        self.writes = 0

    @property
    def state(self) -> tuple[int, int]:
        """Another one after each write by hand and each invalidation."""
        return self._storage.invalidations, self.writes

    def get_remembered(self, entry_key: EntryKey) -> Answer[Any] | NotFound | None:
        """What the memo block around keeps of key; None outside one, and inside no_cache."""
        memo = None if in_no_cache() else active_memo()
        answer = None if memo is None else memo.get(self._storage, entry_key.key)
        return answer._replace(answered_at=self._clock()) if isinstance(answer, Answer) else answer

    def remember(
        self,
        entry_key: EntryKey,
        answer: Answer[Any] | NotFound,
        *,
        state: tuple[int, int],
    ) -> None:
        """Keep answer for the memo block around. ``state``: of the start of the call; a later one makes answer old."""
        memo = None if in_no_cache() else active_memo()
        if memo is not None and state == self.state:
            memo.set(self._storage, entry_key.key, answer)

    def delete_remembered(self, keys: Iterable[str]) -> None:
        memo = active_memo()
        if memo is not None:
            memo.delete_many(self._storage, keys)

    def start_write(self, keys: Iterable[str]) -> None:
        """Before a write by hand: a load that ends after it must not overwrite it."""
        self.writes += 1
        self.delete_remembered(keys)
