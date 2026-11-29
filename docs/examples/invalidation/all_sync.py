# --8<-- [start:show]
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend(), prefix="shop:")


class Report(TypedDict):
    day: str
    orders: int


@cache(ttl=3600, key="report:{day}")
def get_report(day: str) -> Report:
    return Report(day=day, orders=42)  # your slow query


def after_a_fix_of_the_report() -> None:
    get_report.invalidate_all()  # every report is a miss now, whatever its day


def free_the_space() -> int:
    return cache.delete_all(starting_with="report:")  # the keys go now; locks and limits stay


# --8<-- [end:show]
def main() -> None:
    get_report("2026-11-29")
    after_a_fix_of_the_report()
    free_the_space()
