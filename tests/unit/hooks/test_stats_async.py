"""StatsHook: the counts of how calls were answered, by function."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

import pytest

from pashe.hooks import CacheStatus, Hook, StatsHook
from tests.harness.helpers import NewAsyncCache, Source

if TYPE_CHECKING:
    from pashe.hooks import CallEvent


async def test_stats_count_the_answers_of_each_function(new_async_cache: NewAsyncCache) -> None:
    stats = StatsHook()
    source = Source()
    cache = new_async_cache(hooks=[stats])

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(1)
    await get_user(2)

    [(function, counted)] = stats.stats().items()

    assert function.endswith("get_user")
    assert counted.statuses == {CacheStatus.MISS: 2, CacheStatus.HIT: 1}
    assert (counted.calls, round(counted.hit_ratio, 2)) == (3, 0.33)


async def test_clear_forgets_every_count(new_async_cache: NewAsyncCache) -> None:
    stats = StatsHook()
    source = Source()
    cache = new_async_cache(hooks=[stats])

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    stats.clear()

    assert stats.stats() == {}


async def test_a_hook_that_raises_on_a_failed_call_leaves_the_error_of_the_call(new_async_cache: NewAsyncCache) -> None:
    class Broken(Hook):
        @override
        def on_call(self, event: CallEvent, /) -> None:
            raise ZeroDivisionError

    source = Source()
    source.error = ConnectionError("the database is down")
    cache = new_async_cache(hooks=[Broken()])

    @cache(ttl=60)
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    with pytest.raises(ConnectionError) as raised:
        await get_user(1)

    assert raised.value.__notes__ == ["a hook raised on reporting it: ZeroDivisionError()"]
