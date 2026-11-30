from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.async_.cache.loads import AsyncLoadLimit
from pashe._internal.cache.answer import Answer, CallReporter, Found, Missed
from pashe._internal.cache.context import active_memo, forget_answers, forget_every_answer, in_no_cache
from pashe._internal.cache.entry import OnOutage
from pashe._internal.cache.loads import Stopwatch, WhenFull
from pashe.hooks import CacheStatus, Failure, Hook, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping, Sequence

    from pashe._internal.async_.cache.entries import AsyncEntries
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.function import KeyAndTags
    from pashe.options import Invalidation


@final
class AsyncBatchCache[K: Hashable, R]:
    # The cache of one batch function: reads every item at once, loads the missing ones in one call.
    __slots__ = ("_clock", "_entries", "_hooks", "_load_limit", "_policy", "_reporter")

    def __init__(
        self,
        policy: Policy,
        *,
        entries: AsyncEntries[R],
        reporter: CallReporter,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._policy = policy
        self._entries = entries
        self._reporter = reporter
        self._hooks = hooks
        self._clock = clock

        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load_many(
        self,
        keys_and_tags: Mapping[K, KeyAndTags],
        load: AsyncBatchFunction[K, R],
    ) -> dict[K, R]:
        now = self._clock()
        writes_at_start = self._entries.writes
        answers = self._remembered(keys_and_tags, now)
        found = await self._find({item: asked for item, asked in keys_and_tags.items() if item not in answers}, now)
        answers.update({item: one.answer for item, one in found.items() if isinstance(one.answer, Answer)})
        self._report(keys_and_tags, answers)

        missing = {item: one for item, one in found.items() if item not in answers}
        if missing:
            answers.update(await self._load(keys_and_tags, missing, load, writes_at_start=writes_at_start))
        self._remember(keys_and_tags, answers)
        return {item: answers[item].result for item in keys_and_tags if item in answers}

    async def get_many(self, keys_and_tags: Mapping[K, KeyAndTags]) -> dict[K, R]:
        """The fresh results alone, loading nothing; a failing backend raises unless the fallback answers."""
        now = self._clock()
        found: list[Found[R]] = []
        if keys_and_tags and not in_no_cache():
            asked = list(keys_and_tags.values())
            found = await self._entries.find_many(asked, now, on_outage=OnOutage.RAISE)
        answers = {
            item: one.answer
            for item, one in zip(keys_and_tags, found, strict=False)
            if isinstance(one.answer, Answer) and one.answer.status is not CacheStatus.STALE_WHILE_REVALIDATE
        }
        for asked_item, key_and_tags in keys_and_tags.items():
            self._reporter.report(*key_and_tags, answers.get(asked_item, Missed(now)))
        return {item: answer.result for item, answer in answers.items()}

    async def set_many(self, by_key_and_tags: Mapping[KeyAndTags, R]) -> None:
        forget_answers(self._entries.storage, [key for key, _ in by_key_and_tags])
        await self._entries.put_many(by_key_and_tags, self._clock())

    async def refresh(self, keys_and_tags: Mapping[K, KeyAndTags], load: AsyncBatchFunction[K, R]) -> dict[K, R]:
        """Load every item whatever is stored; the stored result of one the load leaves out is deleted."""
        if not keys_and_tags:
            return {}
        writes_at_start = self._entries.writes
        asked = list(keys_and_tags.values())
        found = dict(zip(keys_and_tags, await self._entries.pass_over_many(asked, self._clock()), strict=True))

        stopwatch = Stopwatch()
        load_every = functools.partial(load, list(keys_and_tags))
        loaded = await self._load_limit.run(load_every, stopwatch, key="", when_full=WhenFull.WAIT)

        forget_answers(self._entries.storage, [key for key, _ in asked])
        if self._entries.writes == writes_at_start:
            await self._entries.replace_many(
                [(one, loaded[item]) for item, one in found.items() if item in loaded],
                [one for item, one in found.items() if item not in loaded],
                load_seconds=stopwatch.seconds,
                now=self._clock(),
            )
        return {item: loaded[item] for item in keys_and_tags if item in loaded}

    async def delete_many(self, keys: Sequence[str]) -> int:
        forget_answers(self._entries.storage, keys)
        return await self._entries.delete_many(keys)

    async def invalidate_tags(self, tags: tuple[str, ...], *, invalidation: Invalidation) -> None:
        forget_every_answer()
        await self._entries.storage.invalidate_tags(tags, invalidation=invalidation)

    def _remembered(self, keys_and_tags: Mapping[K, KeyAndTags], now: float) -> dict[K, Answer[R]]:
        """What the memo block around keeps of the items; nothing inside no_cache."""
        memo = None if in_no_cache() else active_memo()
        if memo is None:
            return {}
        kept = {item: memo.get(self._entries.storage, key) for item, (key, _) in keys_and_tags.items()}
        return {item: answer._replace(answered_at=now) for item, answer in kept.items() if isinstance(answer, Answer)}

    def _remember(self, keys_and_tags: Mapping[K, KeyAndTags], answers: Mapping[K, Answer[R]]) -> None:
        memo = None if in_no_cache() else active_memo()
        if memo is not None:
            for item, answer in answers.items():
                memo.keep(self._entries.storage, keys_and_tags[item].key, answer)

    async def _find(self, keys_and_tags: Mapping[K, KeyAndTags], now: float) -> dict[K, Found[R]]:
        asked = list(keys_and_tags.values())
        if not asked:
            return {}
        if in_no_cache():
            every = await self._entries.pass_over_many(asked, now)
        else:
            every = await self._entries.find_many(asked, now, on_outage=OnOutage.WORK_AROUND)
        return dict(zip(keys_and_tags, every, strict=True))

    async def _load(
        self,
        keys_and_tags: Mapping[K, KeyAndTags],
        missing: Mapping[K, Found[R]],
        load: AsyncBatchFunction[K, R],
        *,
        writes_at_start: int,
    ) -> dict[K, Answer[R]]:
        """Load the missing items in one call and keep what it returned; an item it left out has no answer."""
        stopwatch = Stopwatch()
        load_missing = functools.partial(load, list(missing))
        try:
            loaded = await self._load_limit.run(load_missing, stopwatch, key="", when_full=WhenFull.WAIT)
        except Exception as error:
            stale = self._stale_answers(missing, error, load_seconds=stopwatch.seconds)
            if stale is None:
                raise
            self._hooks.on_error(Failure(Operation.LOAD, "", error))
            self._report(keys_and_tags, stale)
            return stale

        now = self._clock()
        answers = await self._keep(
            missing, loaded, load_seconds=stopwatch.seconds, now=now, writes_at_start=writes_at_start
        )
        for item in missing:
            answer = answers.get(item, Missed(now, stopwatch.seconds))
            self._reporter.report(*keys_and_tags[item], answer)
        return answers

    async def _keep(
        self,
        missing: Mapping[K, Found[R]],
        loaded: Mapping[K, R],
        *,
        load_seconds: float,
        now: float,
        writes_at_start: int,
    ) -> dict[K, Answer[R]]:
        """The answers of the items the load returned, kept unless a write by hand came meanwhile: they are old then."""
        returned = [item for item in missing if item in loaded]
        stale_at: Sequence[float | None] = [None for _ in returned]
        if self._entries.writes == writes_at_start:
            stale_at = await self._entries.keep_many(
                [(missing[item], loaded[item]) for item in returned], load_seconds=load_seconds, now=now
            )
        return {
            item: Answer(loaded[item], CacheStatus.MISS, now, load_seconds, item_stale_at)
            for item, item_stale_at in zip(returned, stale_at, strict=True)
        }

    def _stale_answers(
        self,
        missing: Mapping[K, Found[R]],
        error: Exception,
        *,
        load_seconds: float,
    ) -> dict[K, Answer[R]] | None:
        """What answers after the load failed; None unless every item has a stale result in Stale.if_error.

        The items are one call, so with one of them missing the error goes to the caller.
        """
        now = self._clock()
        answers: dict[K, Answer[R]] = {}
        for item, found in missing.items():
            if found.expired is None:
                return None
            windows = self._policy.stale_windows(found.expired, now)
            answer = self._policy.stale_answer(
                found.expired, error, now, windows=windows, load_seconds=load_seconds, when_full=WhenFull.WAIT
            )
            if answer is None:
                return None
            answers[item] = answer
        return answers

    def _report(self, keys_and_tags: Mapping[K, KeyAndTags], answers: Mapping[K, Answer[R]]) -> None:
        for item, answer in answers.items():
            self._reporter.report(*keys_and_tags[item], answer)


type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]
