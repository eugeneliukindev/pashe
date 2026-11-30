from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from pashe._internal.async_.tasks import AsyncLoadLimit
from pashe._internal.cache.call import Stopwatch, WhenFull, in_no_cache
from pashe.hooks import CacheStatus, Failure, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.call import Answer, CallReporter
    from pashe._internal.cache.entry import Encoded, Lookup, Stored
    from pashe._internal.cache.entry_format import EntryFormat
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys import KeyAndTags
    from pashe.hooks import Hook


@final
class AsyncBatchCache[K: Hashable, R]:
    # The cache of one batch function: reads every item at once, loads the missing ones in one call.
    __slots__ = ("_clock", "_entry_format", "_hooks", "_load_limit", "_policy", "_reporter", "_storage")

    def __init__(
        self,
        policy: Policy,
        *,
        storage: AsyncStorage,
        entry_format: EntryFormat,
        reporter: CallReporter,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._policy = policy
        self._storage = storage
        self._entry_format = entry_format
        self._reporter = reporter
        self._hooks = hooks
        self._clock = clock

        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load_many(  # noqa: WPS231 - the read of every item, then one load of the missing ones
        self, keys_and_tags: Mapping[K, KeyAndTags], load: AsyncBatchFunction[K, R]
    ) -> dict[K, R]:
        now = self._clock()
        lookups = await self._storage.lookup_many(list(keys_and_tags.values()), now)
        batch: list[_Pending[K]] = []
        for item, lookup in zip(keys_and_tags, lookups, strict=True):
            pending = _Pending(item, lookup, keys_and_tags[item].tags)
            stored = None if in_no_cache() else self._entry_format.decode(lookup)
            answer = self._policy.answer_for(stored, now, fresh_status=lookup.fresh_status)
            if answer is not None and answer.status is not CacheStatus.NOT_FOUND:
                pending.answer(answer.result)
                self._reporter.report(lookup.key, pending.tags, answer.status, now=now, stale_at=answer.stale_at)
            elif stored is not None and not stored.entry.negative:
                pending.stored = stored
            batch.append(pending)

        missing = [pending for pending in batch if not pending.answered]
        await self._storage.store_many(await self._load(missing, load))
        return {pending.item: pending.result for pending in batch if pending.answered}  # type: ignore[misc]  # decoded as the type of the results

    async def delete(self, key: str) -> bool:
        return await self._storage.delete(key)

    async def invalidate_tags(self, tags: tuple[str, ...], *, invalidation: Invalidation = Invalidation.HARD) -> None:
        await self._storage.invalidate_tags(tags, invalidation=invalidation)

    async def _load(  # noqa: WPS231 - one call of the function, then what it gave each item
        self,
        missing: list[_Pending[K]],
        load: AsyncBatchFunction[K, R],
    ) -> list[tuple[Lookup, Encoded]]:
        """Load the missing items in one call and answer them with what it returned.

        Every item takes the result whole; what it returns is to be kept.
        """
        if not missing:
            return []

        stopwatch = Stopwatch()
        load_missing = functools.partial(load, [pending.item for pending in missing])
        try:
            loaded = await self._load_limit.run(load_missing, stopwatch, key="", when_full=WhenFull.WAIT)
        except Exception as error:
            if not self._answer_stale(missing, error, load_seconds=stopwatch.seconds):
                raise
            return []

        now = self._clock()
        to_store: list[tuple[Lookup, Encoded]] = []
        for pending in missing:
            key = pending.lookup.key
            if pending.item not in loaded:
                self._reporter.report(key, pending.tags, CacheStatus.MISS, now=now, load_seconds=stopwatch.seconds)
                continue
            result = loaded[pending.item]
            encoded = self._entry_format.encode_loaded(result, load_seconds=stopwatch.seconds, key=key, now=now)
            pending.answer(result)
            self._reporter.report(
                key,
                pending.tags,
                CacheStatus.MISS,
                now=now,
                load_seconds=stopwatch.seconds,
                stale_at=None if encoded is None else encoded.entry.stale_at,
            )
            if encoded is not None:
                to_store.append((pending.lookup, encoded))
        return to_store

    def _answer_stale(
        self,
        missing: list[_Pending[K]],
        error: Exception,
        *,
        load_seconds: float,
    ) -> bool:
        """Answer with stale results after the load failed; whether they all answered.

        Each item it was for needs one in Stale.if_error: the items are one call, so with
        one of them missing the error goes to the caller.
        """
        now = self._clock()
        answers: list[Answer] = []
        for pending in missing:
            answer = (
                None
                if pending.stored is None
                else self._policy.stale_answer(
                    pending.stored,
                    error,
                    now,
                    windows=self._policy.stale_windows(pending.stored, now),
                    load_seconds=load_seconds,
                    when_full=WhenFull.WAIT,
                )
            )
            if answer is None:
                return False
            answers.append(answer)

        self._hooks.on_error(Failure(Operation.LOAD, "", error))
        for pending, stale in zip(missing, answers, strict=True):
            pending.answer(stale.result)
            self._reporter.report(
                pending.lookup.key,
                pending.tags,
                stale.status,
                now=now,
                load_seconds=load_seconds,
                stale_at=stale.stale_at,
            )
        return True


type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]


@final
@dataclass(slots=True)
class _Pending[K: Hashable]:
    # an item of a batch call and what the call learns of it, from the read to the keep
    item: K
    lookup: Lookup
    tags: tuple[str, ...]
    answered: bool = False
    result: object = None
    stored: Stored | None = None

    def answer(self, result: object) -> None:
        self.answered = True
        self.result = result
