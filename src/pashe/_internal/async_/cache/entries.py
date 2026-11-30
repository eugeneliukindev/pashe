from __future__ import annotations

from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.answer import Answer, CachedResult, Miss, NotFound, result_of
from pashe._internal.cache.context import active_memo, clear_memo, in_no_cache
from pashe._internal.cache.entry import OnError
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.answer import CallReporter
    from pashe._internal.cache.entry_format import EntryFormat
    from pashe._internal.keys.function import EntryKey
    from pashe.options import Invalidation


@final
class AsyncEntries[R]:
    # The results of one cached function, as they are got, set and deleted: by hand, and on the way of a call.
    # It alone knows which writes by hand came since a read, and what the memo block around remembers.
    __slots__ = ("_clock", "_format", "_reporter", "_storage", "writes")

    def __init__(
        self,
        entry_format: EntryFormat[R],
        *,
        storage: AsyncStorage,
        reporter: CallReporter,
        clock: Callable[[], float],
    ) -> None:
        self._format = entry_format
        self._storage = storage
        self._reporter = reporter
        self._clock = clock

        # the sets and deletes by hand in this process
        self.writes = 0

    @property
    def state(self) -> tuple[int, int]:
        """Another one after each write by hand and each invalidation: a load that started before is old then."""
        return self._storage.invalidations, self.writes

    # By hand

    async def get(self, entry_key: EntryKey) -> R | None:
        """The fresh result alone, loading nothing; a failing backend raises unless the fallback answers."""
        answer: Answer[R] | NotFound | Miss = Miss()
        if not in_no_cache():
            cached = await self.get_cached(entry_key, on_error=OnError.RAISE)
            answer = _fresh(cached)
        self._reporter.report(entry_key, answer)
        return None if isinstance(answer, Miss) else result_of(answer)

    async def get_many(self, entry_keys: Sequence[EntryKey]) -> dict[str, R]:
        """The fresh results by their keys, in one read; a key with none is left out."""
        answers: list[Answer[R] | NotFound | Miss] = [Miss() for _ in entry_keys]
        if entry_keys and not in_no_cache():
            answers = [_fresh(cached) for cached in await self.get_many_cached(entry_keys, on_error=OnError.RAISE)]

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
        self._start_write([entry_key.key])
        new = self._format.encode(result, key=entry_key.key, ttl=ttl, now=self._clock())
        if new is None:
            await self._storage.delete(entry_key.key)
        else:
            await self._storage.set(entry_key, new)

    async def set_many(self, by_entry_key: Mapping[EntryKey, R], *, ttl: float | None = None) -> None:
        """As set for each, in one write of the backend."""
        self._start_write(entry_key.key for entry_key in by_entry_key)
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
        self._start_write([entry_key.key])
        return await self._storage.add(
            entry_key,
            new,
            now=now,
            is_live=lambda stored: self._format.decode(stored, self.writes, now=now).answer is not None,
        )

    async def touch(self, entry_key: EntryKey, *, ttl: float | None = None) -> bool:
        """Store the fresh result of key again, fresh for ttl from now; whether there was one."""
        cached = await self.get_cached(entry_key, on_error=OnError.RAISE)
        if not isinstance(cached.answer, Answer):
            return False
        await self.set(entry_key, cached.answer.result, ttl=ttl)
        return True

    async def delete(self, key: str) -> bool:
        self._start_write([key])
        return await self._storage.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        self._start_write(keys)
        return await self._storage.delete_many(keys)

    async def invalidate(self, tag: str, invalidation: Invalidation) -> None:
        clear_memo()
        await self._storage.invalidate_tags((tag,), invalidation)

    # On the way of a call

    def get_remembered(self, entry_key: EntryKey) -> Answer[R] | NotFound | None:
        """What the memo block around keeps of key; None outside one, and inside no_cache."""
        memo = None if in_no_cache() else active_memo()
        answer = None if memo is None else memo.get(self._storage, entry_key.key)
        return None if answer is None else answer._replace(answered_at=self._clock())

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

    async def get_cached(self, entry_key: EntryKey, *, on_error: OnError) -> CachedResult[R]:
        # before the read: a write that comes during it is seen too
        writes = self.writes
        now = self._clock()
        return self._format.decode(await self._storage.get(entry_key, now, on_error=on_error), writes, now=now)

    async def get_many_cached(self, entry_keys: Sequence[EntryKey], *, on_error: OnError) -> list[CachedResult[R]]:
        """As get_cached for each, in one read of the backend; nothing inside no_cache."""
        if in_no_cache():
            return await self.get_many_uncached(entry_keys)
        writes = self.writes
        now = self._clock()
        stored = await self._storage.get_many(entry_keys, now, on_error=on_error)
        return [self._format.decode(one, writes, now=now) for one in stored]

    async def get_uncached(self, entry_key: EntryKey) -> CachedResult[R]:
        """Nothing, whatever is stored, which is not decoded: for a load whose result takes its place."""
        writes = self.writes
        stored = await self._storage.get(entry_key, self._clock(), on_error=OnError.IGNORE)
        return CachedResult(None, None, stored, writes)

    async def get_many_uncached(self, entry_keys: Sequence[EntryKey]) -> list[CachedResult[R]]:
        writes = self.writes
        stored = await self._storage.get_many(entry_keys, self._clock(), on_error=OnError.IGNORE)
        return [CachedResult(None, None, one, writes) for one in stored]

    async def set_loaded(
        self,
        cached: CachedResult[R],
        result: R,
        *,
        load_seconds: float,
    ) -> Answer[R]:
        """Store what a load after cached returned, unless a write by hand came since; the answer it makes."""
        now = self._clock()
        new = None
        if cached.writes == self.writes:
            new = self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=now)
        stored = new is not None and await self._storage.set_loaded(cached.stored, new)
        stale_at = new.entry.stale_at if stored and new is not None else None
        return Answer(result, CacheStatus.MISS, now, load_seconds, stale_at)

    async def set_many_loaded(
        self,
        loaded: Sequence[_Loaded[R]],
        *,
        load_seconds: float,
    ) -> list[Answer[R]]:
        """As set_loaded for each, in one write of the backend: what was cached is of one read."""
        now = self._clock()
        new = [
            self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=now)
            if cached.writes == self.writes
            else None
            for cached, result in loaded
        ]
        to_set = [(cached.stored, entry) for (cached, _), entry in zip(loaded, new, strict=True) if entry is not None]
        is_set = iter(await self._storage.set_many_loaded(to_set))
        return [
            Answer(
                result,
                CacheStatus.MISS,
                now,
                load_seconds,
                entry.entry.stale_at if entry is not None and next(is_set) else None,
            )
            for (_, result), entry in zip(loaded, new, strict=True)
        ]

    async def set_refreshed(
        self,
        cached: CachedResult[R],
        result: R,
        *,
        load_seconds: float,
    ) -> None:
        """Store a loaded result in place of the stored one, as set_loaded; one the policy refuses deletes it."""
        self._delete_remembered([cached.stored.key])
        if cached.writes != self.writes:
            return
        new = self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=self._clock())
        if new is not None:
            await self._storage.set_loaded(cached.stored, new)
        elif not cached.stored.from_fallback:
            await self._storage.delete(cached.stored.key)

    async def set_many_refreshed(
        self,
        loaded: Sequence[_Loaded[R]],
        left_out: Sequence[CachedResult[R]],
        *,
        load_seconds: float,
    ) -> None:
        """As set_refreshed for each, in one write of the backend; what the load left out is deleted too."""
        every = [*(cached for cached, _ in loaded), *left_out]
        self._delete_remembered(cached.stored.key for cached in every)
        if any(cached.writes != self.writes for cached in every):
            return
        now = self._clock()
        new = [
            (cached, self._format.encode_loaded(result, key=cached.stored.key, load_seconds=load_seconds, now=now))
            for cached, result in loaded
        ]
        await self._storage.set_many_loaded([(cached.stored, entry) for cached, entry in new if entry is not None])
        refused = [*(cached for cached, entry in new if entry is None), *left_out]
        to_delete = [cached.stored.key for cached in refused if not cached.stored.from_fallback]
        if to_delete:
            await self._storage.delete_many(to_delete)

    async def set_not_found(self, cached: CachedResult[R]) -> None:
        """Keep that a load after cached found nothing, as set_loaded, if Negative keeps it."""
        new = self._format.encode_not_found(now=self._clock()) if cached.writes == self.writes else None
        if new is not None:
            await self._storage.set_loaded(cached.stored, new)

    def _start_write(self, keys: Iterable[str]) -> None:
        # before the write: a load that ends after it must not overwrite it
        self.writes += 1
        self._delete_remembered(keys)

    def _delete_remembered(self, keys: Iterable[str]) -> None:
        memo = active_memo()
        if memo is not None:
            memo.delete_many(self._storage, keys)


def _fresh[R](cached: CachedResult[R]) -> Answer[R] | NotFound | Miss:
    """What a get answers with: a fresh result, not one stale while it refreshes."""
    answer = cached.answer
    if answer is None or answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
        return Miss()
    return answer


type _Loaded[R] = tuple[CachedResult[R], R]
