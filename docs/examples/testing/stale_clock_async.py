from typing import override

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.hooks import CacheStatus, Hook, Outcome
from pashe.options import Stale

statuses: list[CacheStatus] = []


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


clock = Clock()


class RecordStatus(Hook):
    @override
    def on_call(self, outcome: Outcome, /) -> None:
        statuses.append(outcome.status)


cache = AsyncCache(AsyncMemoryBackend(clock=clock), hooks=[RecordStatus()], clock=clock)


@cache(ttl=60, stale=Stale(while_revalidate=30))
async def get_rate() -> float:
    return 0.92


async def main() -> None:
    await get_rate()
    clock.now += 70  # past the TTL, inside the stale window
    await get_rate()
    await cache.aclose()  # waits for the refresh in the background
    assert statuses == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE]
