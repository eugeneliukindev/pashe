from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Final, NamedTuple, final

from pashe._internal.cache.answer import Answer
from pashe._internal.cache.context import active_memo, clear_memo, in_no_cache

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from pashe._internal.cache.answer import NotFoundAnswer
    from pashe._internal.cache.storage_async import AsyncStorage
    from pashe._internal.keys.entry_key import EntryKey
    from pashe.options import Invalidation

_BUCKETS: Final = 1024


@final
class Stamp(NamedTuple):
    # what a call started under: an answer or a load of another stamp is old
    invalidations: int
    last_write: object  # of the slot of its key


@final
class AsyncLocalWrites:
    # What changed through this cache in this process since a call started, writes by hand and invalidations:
    # what was loaded or remembered before one is old. A key is told by its slot: a write of another key of the slot
    # only leaves a running load unstored. It owns its answers in a memo block.
    __slots__ = ("_clock", "_invalidations", "_last_writes", "_storage")

    def __init__(self, storage: AsyncStorage, *, clock: Callable[[], float]) -> None:
        self._storage = storage
        self._clock = clock

        # a new object a write, not a count: no write of another thread is lost between a read and an addition
        self._last_writes = [object() for _ in range(_BUCKETS)]
        self._invalidations = 0

    @property
    def remembers(self) -> bool:
        """Whether a memo block is around, and it may answer: inside no_cache it may not."""
        return active_memo() is not None and not in_no_cache()

    def last_write(self, key: str) -> object:
        """Another object after each set and delete of key by hand."""
        return self._last_writes[hash(key) % _BUCKETS]

    def stamp(self, key: str) -> Stamp:
        """Another one after each write of key by hand and each invalidation."""
        return Stamp(self._invalidations, self.last_write(key))

    def get_remembered(self, entry_key: EntryKey) -> Answer[Any] | NotFoundAnswer | None:
        """What the memo block around keeps of key."""
        memo = active_memo() if self.remembers else None
        answer = None if memo is None else memo.get(self, entry_key.key)
        return dataclasses.replace(answer, answered_at=self._clock()) if isinstance(answer, Answer) else answer

    def remember(
        self,
        entry_key: EntryKey,
        answer: Answer[Any] | NotFoundAnswer,
        *,
        state: Stamp,
    ) -> None:
        """Keep answer for the memo block around. ``state``: of the start of the call; a later one makes answer old."""
        memo = active_memo() if self.remembers else None
        if memo is not None and state == self.stamp(entry_key.key):
            memo.set(self, entry_key.key, answer)

    def delete_remembered(self, keys: Iterable[str]) -> None:
        memo = active_memo()
        if memo is not None:
            memo.delete_many(self, keys)

    def mark_written(self, keys: Iterable[str]) -> None:
        """Before a write by hand: a load that ends after it must not overwrite it."""
        written = list(keys)
        for key in written:
            self._last_writes[hash(key) % _BUCKETS] = object()

        self.delete_remembered(written)

    async def invalidate_tags(self, tags: Sequence[str], mode: Invalidation) -> None:
        """Make the results of tags misses in the backend, or stale for SOFT, and old for every load and memo answer of now."""
        # names no keys: whatever a memo block keeps may be of one of the tags, of this cache or another over it
        clear_memo()
        try:
            await self._storage.invalidate_tags(tags, mode, self._clock())
        finally:
            # counted after the write: a load that started meanwhile may have read the old data
            self._invalidations += 1
