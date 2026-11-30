from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.async_.cache.loads import AsyncLoadLimit
from pashe._internal.cache.answer import Answer, Miss
from pashe._internal.cache.entry import OnError
from pashe._internal.cache.loads import Stopwatch, WhenFull
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable, Mapping

    from pashe._internal.async_.cache.cached_results import AsyncCachedResults
    from pashe._internal.cache.answer import CachedResult, CallReporter
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.function import EntryKey
    from pashe.hooks import Hook

type AsyncBatchFunction[K: Hashable, R] = Callable[[list[K]], Awaitable[Mapping[K, R]]]

type _Answers[K: Hashable, R] = dict[K, Answer[R]]
type _Cached[K: Hashable, R] = dict[K, CachedResult[R]]


@final
class AsyncBatchCalls[K: Hashable, R]:
    # The calls of one batch function: reads every item at once, loads the missing ones in one call.
    __slots__ = ("_cached_results", "_clock", "_hooks", "_load_limit", "_policy", "_reporter")

    def __init__(
        self,
        policy: Policy,
        *,
        cached_results: AsyncCachedResults[R],
        reporter: CallReporter,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._policy = policy
        self._cached_results = cached_results
        self._reporter = reporter
        self._hooks = hooks
        self._clock = clock

        self._load_limit = AsyncLoadLimit(policy.load)

    async def get_or_load(self, entry_keys: Mapping[K, EntryKey], load: AsyncBatchFunction[K, R]) -> dict[K, R]:
        state = self._cached_results.changes.state
        answers, missing = await self._get(entry_keys)
        for answered in answers:
            self._reporter.report(entry_keys[answered], answers[answered])

        if missing:
            stopwatch = Stopwatch()
            loaded = await self._load(missing, load, stopwatch)
            for missed in missing:
                self._reporter.report(entry_keys[missed], loaded.get(missed, Miss(load_seconds=stopwatch.seconds)))
            answers.update(loaded)

        for to_remember, answer in answers.items():
            self._cached_results.changes.remember(entry_keys[to_remember], answer, state=state)
        return {item: answers[item].result for item in entry_keys if item in answers}

    async def refresh(self, entry_keys: Mapping[K, EntryKey], load: AsyncBatchFunction[K, R]) -> dict[K, R]:
        """Load every item whatever is stored; the stored result of one the load leaves out is deleted."""
        if not entry_keys:
            return {}
        every = await self._cached_results.get_many_uncached(list(entry_keys.values()))
        stopwatch = Stopwatch()
        load_every = functools.partial(load, list(entry_keys))
        loaded = await self._load_limit.run(load_every, stopwatch, key="", when_full=WhenFull.WAIT)

        cached = dict(zip(entry_keys, every, strict=True))
        await self._cached_results.set_many_refreshed(
            [(one, loaded[item]) for item, one in cached.items() if item in loaded],
            [one for item, one in cached.items() if item not in loaded],
            load_seconds=stopwatch.seconds,
        )
        return {item: loaded[item] for item in entry_keys if item in loaded}

    async def _get(self, entry_keys: Mapping[K, EntryKey]) -> tuple[_Answers[K, R], _Cached[K, R]]:
        """The answers of the items that have one, and what the others have instead, such as a stale result."""
        remembered = {
            item: self._cached_results.changes.get_remembered(entry_key) for item, entry_key in entry_keys.items()
        }
        answers = {item: answer for item, answer in remembered.items() if isinstance(answer, Answer)}
        asked = {item: entry_key for item, entry_key in entry_keys.items() if item not in answers}
        if not asked:
            return answers, {}

        missing: dict[K, CachedResult[R]] = {}
        every = await self._cached_results.get_many(list(asked.values()), on_error=OnError.IGNORE)
        for item, cached in zip(asked, every, strict=True):
            if isinstance(cached.answer, Answer):
                answers[item] = cached.answer
            else:
                missing[item] = cached
        return answers, missing

    async def _load(
        self,
        missing: Mapping[K, CachedResult[R]],
        load: AsyncBatchFunction[K, R],
        stopwatch: Stopwatch,
    ) -> dict[K, Answer[R]]:
        """Load the missing items in one call and set what it returned; an item it left out has no answer."""
        load_missing = functools.partial(load, list(missing))
        try:
            loaded = await self._load_limit.run(load_missing, stopwatch, key="", when_full=WhenFull.WAIT)
        except Exception as error:
            stale = self._stale_answers(missing, error, load_seconds=stopwatch.seconds)
            if stale is None:
                raise
            self._hooks.on_error(Failure(Operation.LOAD, "", error))
            return stale

        returned = [item for item in missing if item in loaded]
        answers = await self._cached_results.set_many(
            [(missing[item], loaded[item]) for item in returned], load_seconds=stopwatch.seconds
        )
        return dict(zip(returned, answers, strict=True))

    def _stale_answers(
        self,
        missing: Mapping[K, CachedResult[R]],
        error: Exception,
        *,
        load_seconds: float,
    ) -> dict[K, Answer[R]] | None:
        """What answers after the load failed; None unless every item has a stale result in Stale.if_error.

        The items are one call, so with one of them missing the error goes to the caller.
        """
        now = self._clock()
        answers: dict[K, Answer[R]] = {}
        for item, cached in missing.items():
            if cached.stale is None:
                return None
            answer = self._policy.stale_answer(
                cached.stale, error, now, load_seconds=load_seconds, when_full=WhenFull.WAIT
            )
            if answer is None:
                return None
            answers[item] = answer
        return answers
