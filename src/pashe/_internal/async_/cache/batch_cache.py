from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from pashe._internal.async_.tasks import AsyncLoadLimit, aload_within
from pashe._internal.cache.call import Stopwatch, in_no_cache
from pashe.hooks import CacheStatus, Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping

    from pashe._internal.async_.cache.storage import AsyncStorage
    from pashe._internal.cache.call import Answer, CallReporter
    from pashe._internal.cache.entry import EntryFormat, Lookup, Stored
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys import KeyAndTags
    from pashe.hooks import Hook


@final
class AsyncBatchCache[K: Hashable, R]:
    # The cache of one batch function: reads every item at once, loads the missing ones in one call.
    __slots__ = ("_entry_format", "_hooks", "_load_limit", "_policy", "_reporter", "_storage")

    def __init__(
        self,
        policy: Policy,
        *,
        storage: AsyncStorage,
        entry_format: EntryFormat,
        reporter: CallReporter,
        hooks: Hook,
    ) -> None:
        self._policy = policy
        self._storage = storage
        self._entry_format = entry_format
        self._reporter = reporter
        self._hooks = hooks

        self._load_limit = AsyncLoadLimit(policy.load.max_at_once)

    async def get_or_load_many(  # noqa: WPS231 - the read of every item, then one load of the missing ones
        self, keys_and_tags: Mapping[K, KeyAndTags], load: AsyncBatchFunction[K, R]
    ) -> dict[K, R]:
        lookups = await self._storage.lookup_many(list(keys_and_tags.values()))
        no_cache = in_no_cache()  # no entry answers: every item loads, and is kept for the calls after it
        batch: list[_Pending[K]] = []
        for item, lookup in zip(keys_and_tags, lookups, strict=True):
            pending = _Pending(item, lookup, keys_and_tags[item].tags)
            stored = None if no_cache else self._entry_format.decode(lookup)
            answer = self._policy.answer_for(stored, fresh_status=lookup.fresh_status)
            if answer is not None and answer.status is not CacheStatus.NOT_FOUND:  # a batch keeps no "not found"
                pending.answer(answer.result)
                self._reporter.report(lookup.key, pending.tags, answer.status, stale_at=answer.stale_at)
            elif stored is not None and not stored.entry.negative:
                pending.stored = stored
            batch.append(pending)

        missing = [pending for pending in batch if not pending.answered]
        await self._storage.store_many(await self._load(missing, load))
        return {pending.item: pending.result for pending in batch if pending.answered}  # type: ignore[misc]  # decoded as the type of the results

    async def delete(self, key: str) -> bool:
        return await self._storage.delete(key)

    async def invalidate_tags(self, tags: tuple[str, ...]) -> None:
        await self._storage.invalidate_tags(tags)

    async def _load(  # noqa: WPS231 - one call of the function, then what it gave each item
        self,
        missing: list[_Pending[K]],
        load: AsyncBatchFunction[K, R],
    ) -> list[tuple[Lookup, Stored]]:
        """Load the missing items in one call and answer them with what it returned.

        Every item takes the result whole; what it returns is to be kept.
        """
        if not missing:
            return []

        stopwatch = Stopwatch()
        in_slot = functools.partial(self._load_in_place, [pending.item for pending in missing], load, stopwatch)
        try:
            loaded = await aload_within(self._policy.load.timeout, in_slot, "")  # Load.timeout counts the wait too
        except Exception as error:
            if not self._answer_stale(missing, error, load_seconds=stopwatch.seconds):
                raise
            return []

        to_store: list[tuple[Lookup, Stored]] = []
        for pending in missing:
            key = pending.lookup.key
            if pending.item not in loaded:  # the function left it out: absent from the result, not kept
                self._reporter.report(key, pending.tags, CacheStatus.MISS, load_seconds=stopwatch.seconds)
                continue
            result = loaded[pending.item]
            stored = self._entry_format.encode_loaded(result, load_seconds=stopwatch.seconds, key=key)
            pending.answer(result)
            self._reporter.report(
                key,
                pending.tags,
                CacheStatus.MISS,
                load_seconds=stopwatch.seconds,
                stale_at=None if stored is None else stored.entry.stale_at,
            )
            if stored is not None:
                to_store.append((pending.lookup, stored))
        return to_store

    async def _load_in_place(
        self,
        items: list[K],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
    ) -> Mapping[K, R]:
        async with self._load_limit.slot(wait=True):
            with stopwatch:
                return await load(items)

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
        answers: list[Answer] = []
        for pending in missing:
            answer = (
                None
                if pending.stored is None
                else self._policy.stale_answer(pending.stored, error, load_seconds=load_seconds, has_stale_answer=False)
            )
            if answer is None:
                return False
            answers.append(answer)

        self._hooks.on_error(Failure(Operation.LOAD, "", error))
        for pending, stale in zip(missing, answers, strict=True):
            pending.answer(stale.result)
            self._reporter.report(
                pending.lookup.key, pending.tags, stale.status, load_seconds=load_seconds, stale_at=stale.stale_at
            )
        return True


type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]


@final
@dataclass(slots=True)
class _Pending[K: Hashable]:
    # an item of a batch call and what the call learns of it, from the read to the keep
    item: K
    lookup: Lookup  # what the read found under its key, and where a load keeps it
    tags: tuple[str, ...]
    answered: bool = False
    result: object = None  # decoded as the type of the results, once answered
    stored: Stored | None = None  # what the backend kept past its TTL: it may answer if the load fails

    def answer(self, result: object) -> None:
        self.answered = True
        self.result = result
