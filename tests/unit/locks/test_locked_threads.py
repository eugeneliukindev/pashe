"""locked of threads: the calls of a def function of one key run one at a time, and a function of the other kind is refused."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncLocks, NewLocks


def test_locked_runs_calls_of_one_key_one_at_a_time(new_locks: NewLocks) -> None:
    locks = new_locks()
    running = peak = 0
    guard = threading.Lock()

    @locks.locked(ttl=5, key="report:{report_id}")
    def build(report_id: int) -> int:
        nonlocal running, peak
        with guard:
            running += 1
            peak = max(peak, running)
        time.sleep(0.02)
        with guard:
            running -= 1
        return report_id

    threads = [threading.Thread(target=build, args=(1,)) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak == 1


def test_a_function_of_the_other_kind_is_refused(new_locks: NewLocks, new_async_locks: NewAsyncLocks) -> None:
    async def aload() -> None:
        return None

    def load() -> None:
        return None

    with pytest.raises(TypeError, match="AsyncLocks"):
        new_locks().locked(ttl=5)(aload)
    with pytest.raises(TypeError, match="Locks"):
        new_async_locks().locked(ttl=5)(load)  # type: ignore[arg-type]
