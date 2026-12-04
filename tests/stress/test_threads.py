"""Many threads on one object at once: what must hold without the GIL too, as the sessions free_threaded run them."""

from __future__ import annotations

import itertools
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from pashe import Cache, Locks
from pashe.backends import MemoryBackend
from pashe.hooks import StatsHook

if TYPE_CHECKING:
    from collections.abc import Callable

_THREADS = 8
_ROUNDS = 400


def _together(work: Callable[[int], object]) -> None:
    """Run work in every thread, each started at the same moment, and raise what one of them raised."""
    start = threading.Barrier(_THREADS)

    def run(number: int) -> None:
        start.wait()
        for _ in range(_ROUNDS):
            work(number)

    with ThreadPoolExecutor(_THREADS) as pool:
        for done in [pool.submit(run, number) for number in range(_THREADS)]:
            done.result()


def test_counts_of_a_memory_backend_add_up() -> None:
    backend = MemoryBackend()

    _together(lambda _: backend.incr("n", 1))

    assert backend.get("n") == str(_THREADS * _ROUNDS).encode()


def test_a_memory_backend_keeps_its_limit_while_threads_write() -> None:
    backend = MemoryBackend(max_entries=10)
    keys = [f"key:{number}" for number in range(100)]
    turns = itertools.count()

    _together(lambda _: backend.set(keys[next(turns) % len(keys)], b"v"))

    assert sum(value is not None for value in backend.get_many(keys)) <= 10


def test_a_lock_lets_in_no_more_than_its_holders() -> None:
    locks = Locks(MemoryBackend())
    inside = 0
    most = 0
    counted = threading.Lock()

    def hold(_: int) -> None:
        nonlocal inside, most
        with locks.lock("report", ttl=10, max_holders=2):
            with counted:
                inside += 1
                most = max(most, inside)
            with counted:
                inside -= 1

    _together(hold)

    assert most <= 2


def test_stats_count_every_call_of_every_thread() -> None:
    stats = StatsHook()
    cache = Cache(MemoryBackend(), hooks=[stats])

    @cache(ttl=60, key="rate:{currency}")
    def get_rate(currency: str) -> str:
        return currency

    _together(lambda number: get_rate(f"c{number % 3}"))

    assert sum(calls.calls for calls in stats.stats().values()) == _THREADS * _ROUNDS
