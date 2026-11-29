# --8<-- [start:show]
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:")


class Report(TypedDict):
    day: str
    orders: int


@cache(ttl=3600, key="report:{day}")
async def get_report(day: str) -> Report:
    return Report(day=day, orders=42)  # your slow query


async def after_a_fix_of_the_report() -> None:
    await get_report.invalidate_all()  # every report is a miss now, whatever its day


async def free_the_space() -> int:
    return await cache.delete_all(starting_with="report:")  # the keys go now; locks and limits stay


# --8<-- [end:show]
async def main() -> None:
    await get_report("2026-11-29")
    await after_a_fix_of_the_report()
    await free_the_space()
