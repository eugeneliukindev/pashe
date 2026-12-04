"""Where a counter of fences starts once the backend lost it: from the clock, past the last start of the process."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pashe._internal.locks.lock_base import FenceStarts

if TYPE_CHECKING:
    import pytest


def test_a_start_goes_past_the_last_while_the_clock_stands_still(monkeypatch: pytest.MonkeyPatch) -> None:
    # a coarse clock, as of Windows before Python 3.13, gives one value for many calls
    monkeypatch.setattr(time, "time_ns", lambda: 1_000_000_000)
    starts = FenceStarts()

    first = starts.next()
    second = starts.next()

    assert second > first == 1_000_000
