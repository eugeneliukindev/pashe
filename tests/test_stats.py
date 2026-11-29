"""StatsHook: the counts of how calls were answered, by function."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pashe.hooks import CacheStatus, StatsHook
from tests.harness.helpers import Source, cached_function, call

if TYPE_CHECKING:
    from tests.harness.helpers import Side


async def test_stats_count_the_answers_of_each_function(side: Side) -> None:
    stats = StatsHook()
    cache = side.new_cache(side.memory(), hooks=[stats])
    get_user = cached_function(cache, Source(), ttl=60)
    await call(get_user, 1)
    await call(get_user, 1)
    await call(get_user, 2)

    [(function, counted)] = stats.stats().items()

    assert function.endswith("get_user")
    assert counted.statuses == {CacheStatus.MISS: 2, CacheStatus.HIT: 1}
    assert (counted.calls, round(counted.hit_ratio, 2)) == (3, 0.33)


async def test_clear_forgets_every_count(side: Side) -> None:
    stats = StatsHook()
    get_user = cached_function(side.new_cache(side.memory(), hooks=[stats]), Source(), ttl=60)
    await call(get_user, 1)

    stats.clear()

    assert stats.stats() == {}
