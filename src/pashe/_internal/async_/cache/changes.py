from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.cache.answer import Answer
from pashe._internal.cache.context import active_memo, in_no_cache

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.answer import NotFound
    from pashe._internal.keys.function import EntryKey

_SLOTS: Final = 1024


@final
class AsyncChanges:
    # What changed through this cache, in this process, since a call started: the writes by hand and the
    # invalidations. What was loaded or remembered before one is old. The keys are without end, so each is
    # told by its slot: a write of another key of the slot makes a load that runs go unstored, and no more.
    __slots__ = ("_clock", "_last_writes", "_storage")

    def __init__(self, storage: AsyncStorage, *, clock: Callable[[], float]) -> None:
        self._storage = storage
        self._clock = clock

        # a new object a write, not a count: no write of another thread is lost between a read and an addition
        self._last_writes = [object() for _ in range(_SLOTS)]

    @property
    def remembers(self) -> bool:
        """Whether a memo block is around, and it may answer: inside no_cache it may not."""
        return active_memo() is not None and not in_no_cache()

    def get_last_write(self, key: str) -> object:
        """Another object after each set and delete of key by hand."""
        return self._last_writes[hash(key) % _SLOTS]

    def get_state(self, key: str) -> tuple[int, object]:
        """Another one after each write of key by hand and each invalidation."""
        return self._storage.invalidations, self.get_last_write(key)

    def get_remembered(self, entry_key: EntryKey) -> Answer[Any] | NotFound | None:
        """What the memo block around keeps of key."""
        memo = active_memo() if self.remembers else None
        answer = None if memo is None else memo.get(self._storage, entry_key.key)
        return dataclasses.replace(answer, answered_at=self._clock()) if isinstance(answer, Answer) else answer

    def remember(
        self,
        entry_key: EntryKey,
        answer: Answer[Any] | NotFound,
        *,
        state: tuple[int, object],
    ) -> None:
        """Keep answer for the memo block around. ``state``: of the start of the call; a later one makes answer old."""
        memo = active_memo() if self.remembers else None
        if memo is not None and state == self.get_state(entry_key.key):
            memo.set(self._storage, entry_key.key, answer)

    def delete_remembered(self, keys: Iterable[str]) -> None:
        memo = active_memo()
        if memo is not None:
            memo.delete_many(self._storage, keys)

    def start_write(self, keys: Iterable[str]) -> None:
        """Before a write by hand: a load that ends after it must not overwrite it."""
        written = list(keys)
        for key in written:
            self._last_writes[hash(key) % _SLOTS] = object()
        self.delete_remembered(written)
