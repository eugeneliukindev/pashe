from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Answer, CachedResult, Miss, NotFound, result_of
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe._internal.async_.cache.cached_results import AsyncCachedResults
    from pashe._internal.async_.cache.changes import AsyncChanges
    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.answer import CallReporter
    from pashe._internal.cache.entry_format import EntryFormat
    from pashe._internal.keys.function import EntryKey
    from pashe.options import Invalidation


@final
class AsyncManualResults[R]:
    # The results of one cached function by hand: read with no load, written, deleted and declared old.
    __slots__ = ("_cached_results", "_changes", "_clock", "_format", "_reporter", "_storage")

    def __init__(
        self,
        entry_format: EntryFormat[R],
        *,
        cached_results: AsyncCachedResults[R],
        storage: AsyncStorage,
        changes: AsyncChanges,
        reporter: CallReporter,
        clock: Callable[[], float],
    ) -> None:
        self._format = entry_format
        self._cached_results = cached_results
        self._storage = storage
        self._changes = changes
        self._reporter = reporter
        self._clock = clock

    async def get(self, entry_key: EntryKey) -> R | None:
        """The fresh result alone, loading nothing; a failing backend raises unless the fallback answers."""
        answer: Answer[R] | NotFound | Miss = Miss()
        if not in_no_cache():
            cached = await self._cached_results.get(entry_key, on_error=OnError.RAISE)
            answer = _fresh(cached)
        self._reporter.report(entry_key, answer)
        return None if isinstance(answer, Miss) else result_of(answer)

    async def get_many(self, entry_keys: Sequence[EntryKey]) -> dict[str, R]:
        """The fresh results by their keys, in one read; a key with none is left out."""
        answers: list[Answer[R] | NotFound | Miss] = [Miss() for _ in entry_keys]
        if entry_keys and not in_no_cache():
            answers = [
                _fresh(cached) for cached in await self._cached_results.get_many(entry_keys, on_error=OnError.RAISE)
            ]

        fresh: dict[str, R] = {}
        for entry_key, answer in zip(entry_keys, answers, strict=True):
            self._reporter.report(entry_key, answer)
            result = None if isinstance(answer, Miss) else result_of(answer)
            if result is not None:
                fresh[entry_key.key] = result
        return fresh

    async def set(
        self,
        entry_key: EntryKey,
        result: R,
        *,
        ttl: float | None = None,
    ) -> None:
        """Store a result given by hand; one the policy does not store deletes the stored one.

        ``ttl``: seconds in place of the ttl of the policy.
        """
        self._changes.start_write([entry_key.key])
        new = self._format.encode(result, key=entry_key.key, ttl=ttl, now=self._clock())
        if new is None:
            await self._storage.delete(entry_key.key)
        else:
            await self._storage.set(entry_key, new)

    async def set_many(self, by_entry_key: Mapping[EntryKey, R], *, ttl: float | None = None) -> None:
        """As set for each, in one write of the backend."""
        self._changes.start_write(entry_key.key for entry_key in by_entry_key)
        now = self._clock()
        encoded = {
            entry_key: self._format.encode(result, key=entry_key.key, ttl=ttl, now=now)
            for entry_key, result in by_entry_key.items()
        }
        new = {entry_key: entry for entry_key, entry in encoded.items() if entry is not None}
        refused = [entry_key.key for entry_key in encoded.keys() - new.keys()]
        if refused:
            await self._storage.delete_many(refused)
        if new:
            await self._storage.set_many(new)

    async def add(
        self,
        entry_key: EntryKey,
        result: R,
        *,
        ttl: float | None = None,
    ) -> bool:
        """Store result unless a call would answer from key now; whether it stored. ``ttl`` as in set."""
        now = self._clock()
        new = self._format.encode(result, key=entry_key.key, ttl=ttl, now=now)
        if new is None:
            return False
        self._changes.start_write([entry_key.key])
        return await self._storage.add(
            entry_key,
            new,
            now=now,
            is_live=lambda stored: self._format.decode(stored, self._changes.writes, now=now).answer is not None,
        )

    async def touch(self, entry_key: EntryKey, *, ttl: float | None = None) -> bool:
        """Store the fresh result of key again, fresh for ttl from now; whether there was one."""
        cached = await self._cached_results.get(entry_key, on_error=OnError.RAISE)
        if not isinstance(cached.answer, Answer):
            return False
        await self.set(entry_key, cached.answer.result, ttl=ttl)
        return True

    async def delete(self, key: str) -> bool:
        self._changes.start_write([key])
        return await self._storage.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        self._changes.start_write(keys)
        return await self._storage.delete_many(keys)

    async def invalidate(self, tag: str, invalidation: Invalidation) -> None:
        await self._storage.invalidate_tags((tag,), invalidation)


def _fresh[R](cached: CachedResult[R]) -> Answer[R] | NotFound | Miss:
    """What a get answers with: a fresh result, not one stale while it refreshes."""
    answer = cached.answer
    if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
        return Miss()
    return answer
