from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.async_.tasks import AsyncLoadLimit
from pashe._internal.cache.answer import Answer, Found
from pashe._internal.cache.call import CallReporter, Stopwatch, WhenFull
from pashe._internal.cache.context import forget_answers, forget_every_answer, in_no_cache
from pashe._internal.cache.entry import OnOutage
from pashe.hooks import CacheStatus, Failure, Hook, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping

    from pashe._internal.async_.cache.entries import AsyncEntries
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys import KeyAndTags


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
        asked = list(keys_and_tags.values())
        if in_no_cache():
            every = await self._entries.pass_over_many(asked, now)
        else:
            every = await self._entries.find_many(asked, now, on_outage=OnOutage.WORK_AROUND)
        found = dict(zip(keys_and_tags, every, strict=True))

        answers = {item: one.answer for item, one in found.items() if isinstance(one.answer, Answer)}
        self._report(keys_and_tags, answers)

        missing = {item: one for item, one in found.items() if item not in answers}
        if missing:
            answers.update(await self._load(keys_and_tags, missing, load))
        return {item: answers[item].result for item in keys_and_tags if item in answers}

    async def delete(self, key: str) -> bool:
        forget_answers(self._entries.storage, [key])
        return await self._entries.delete(key)

    async def invalidate_tags(self, tags: tuple[str, ...], *, invalidation: Invalidation = Invalidation.HARD) -> None:
        forget_every_answer()
        await self._entries.storage.invalidate_tags(tags, invalidation=invalidation)

    async def _load(
        self,
        keys_and_tags: Mapping[K, KeyAndTags],
        missing: Mapping[K, Found[R]],
        load: AsyncBatchFunction[K, R],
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

        return await self._keep(keys_and_tags, missing, loaded, load_seconds=stopwatch.seconds)

    async def _keep(
        self,
        keys_and_tags: Mapping[K, KeyAndTags],
        missing: Mapping[K, Found[R]],
        loaded: Mapping[K, R],
        *,
        load_seconds: float,
    ) -> dict[K, Answer[R]]:
        now = self._clock()
        returned = [item for item in missing if item in loaded]
        stale_at = await self._entries.keep_many(
            [(missing[item], loaded[item]) for item in returned], load_seconds=load_seconds, now=now
        )
        answers = {
            item: Answer(loaded[item], CacheStatus.MISS, now, load_seconds, item_stale_at)
            for item, item_stale_at in zip(returned, stale_at, strict=True)
        }
        self._report(keys_and_tags, answers)
        for item in missing:
            if item not in answers:
                self._reporter.report(*keys_and_tags[item], CacheStatus.MISS, now=now, load_seconds=load_seconds)
        return answers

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
            self._reporter.report(
                *keys_and_tags[item],
                answer.status,
                now=answer.answered_at,
                load_seconds=answer.load_seconds,
                stale_at=answer.stale_at,
            )


type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]
