from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.answer import Answer, CachedResult, Miss, NotFoundAnswer, result_of
from pashe._internal.cache.context import in_no_cache
from pashe._internal.cache.entry import OnError
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pashe._internal.cache.answer import CallReporter
    from pashe._internal.cache.call_results_async import AsyncCallResults
    from pashe._internal.cache.entry_codec import EntryCodec
    from pashe._internal.cache.local_writes_async import AsyncLocalWrites
    from pashe._internal.cache.storage_async import AsyncStorage
    from pashe._internal.keys.entry_key import EntryKey
    from pashe.options import Invalidation


@final
class AsyncManualResults[R]:
    # The results of one cached function by hand: read with no load, written, deleted and declared old.
    __slots__ = ("_call_results", "_entry_codec", "_local_writes", "_reporter", "_storage")

    def __init__(
        self,
        entry_codec: EntryCodec[R],
        *,
        call_results: AsyncCallResults[R],
        storage: AsyncStorage,
        local_writes: AsyncLocalWrites,
        reporter: CallReporter,
    ) -> None:
        self._entry_codec = entry_codec
        self._call_results = call_results
        self._storage = storage
        self._local_writes = local_writes
        self._reporter = reporter

    async def get[D](self, entry_key: EntryKey, default: D) -> R | D:
        """The fresh result alone, loading nothing, default if none is; a failing backend raises unless the fallback answers."""
        answer: Answer[R] | NotFoundAnswer | Miss = Miss()
        if not in_no_cache():
            cached = await self._call_results.get(entry_key, on_error=OnError.RAISE)
            answer = _fresh_answer(cached)

        self._reporter.report(entry_key, answer)
        return default if isinstance(answer, Miss) else result_of(answer)

    async def get_many(self, entry_keys: Sequence[EntryKey]) -> dict[str, R]:
        """The fresh results by their keys, in one read; a key with none is left out."""
        answers: list[Answer[R] | NotFoundAnswer | Miss] = [Miss() for _ in entry_keys]
        if entry_keys and not in_no_cache():
            answers = [
                _fresh_answer(cached)
                for cached in await self._call_results.get_many(entry_keys, on_error=OnError.RAISE)
            ]

        fresh: dict[str, R] = {}
        for entry_key, answer in zip(entry_keys, answers, strict=True):
            self._reporter.report(entry_key, answer)
            if not isinstance(answer, Miss):
                fresh[entry_key.key] = result_of(answer)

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
        self._local_writes.mark_written([entry_key.key])

        new = self._entry_codec.encode(result, entry_key=entry_key, ttl=ttl)
        if new is None:
            await self._storage.delete(entry_key.key)
        else:
            await self._storage.set(entry_key, new)

    async def set_many(self, by_entry_key: Mapping[EntryKey, R], *, ttl: float | None = None) -> None:
        """As set for each, in one write of the backend."""
        self._local_writes.mark_written(entry_key.key for entry_key in by_entry_key)

        encoded = {
            entry_key: self._entry_codec.encode(result, entry_key=entry_key, ttl=ttl)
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
        new = self._entry_codec.encode(result, entry_key=entry_key, ttl=ttl)
        if new is None:
            return False

        self._local_writes.mark_written([entry_key.key])
        return await self._storage.add(
            entry_key,
            new,
            is_live=lambda stored: self._entry_codec.decode(stored)[0] is not None,
        )

    async def touch(self, entry_key: EntryKey, *, ttl: float | None = None) -> bool:
        """Store the fresh result of key again, fresh for ttl from now; whether there was one."""
        cached = await self._call_results.get(entry_key, on_error=OnError.RAISE)
        if not isinstance(cached.answer, Answer):
            return False

        await self.set(entry_key, cached.answer.result, ttl=ttl)
        return True

    async def delete(self, key: str) -> bool:
        self._local_writes.mark_written([key])
        return await self._storage.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        self._local_writes.mark_written(keys)
        return await self._storage.delete_many(keys)

    async def invalidate(self, tag: str, mode: Invalidation) -> None:
        await self._local_writes.invalidate_tags((tag,), mode)


def _fresh_answer[R](cached: CachedResult[R]) -> Answer[R] | NotFoundAnswer | Miss:
    """What a get answers with: a fresh result, not one stale while it refreshes."""
    answer = cached.answer
    if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
        return Miss()
    return answer
