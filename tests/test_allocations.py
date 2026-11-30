"""How much memory a hit asks for: a step back here slows every call of a cached function."""

from __future__ import annotations

import gc
import sys
from typing import TYPE_CHECKING, Final

import pytest

from tests.harness.helpers import SYNC, Source, cached_function

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FrameType

    from _typeshed import TraceFunction

_MOST_BLOCKS_OF_A_HIT: Final = 115  # measured 104, and a tenth more

# each version of Python allocates in its own way: the limit is of one
_MEASURED = pytest.mark.skipif(
    sys.version_info[:2] != (3, 15) or not sys._is_gil_enabled(),  # noqa: SLF001 - the documented name of it
    reason="the limit is measured on Python 3.15 with the GIL",
)


@_MEASURED
def test_a_hit_allocates_no_more_blocks_than_measured() -> None:
    get_user = cached_function(SYNC.new_cache(), Source(), ttl=300, key="user:{user_id}")
    get_user(1)

    blocks = _allocated_blocks(lambda: get_user(1))

    assert blocks <= _MOST_BLOCKS_OF_A_HIT


def _allocated_blocks(hit: Callable[[], object]) -> int:
    """The blocks hit allocates, those it frees on the way too, which a snapshot of tracemalloc does not see.

    The least of several runs: a run may fill a cache of the interpreter.
    """
    allocated = 0
    last = 0

    def count(frame: FrameType, _event: str, _arg: object) -> TraceFunction:
        nonlocal allocated, last
        frame.f_trace_opcodes = True
        allocated += max(0, sys.getallocatedblocks() - last)
        last = sys.getallocatedblocks()
        return count

    for _ in range(50):
        hit()
    counts = []
    tracer = sys.gettrace()
    gc.disable()
    try:
        for _ in range(10):
            allocated = 0
            last = sys.getallocatedblocks()
            sys.settrace(count)
            hit()
            sys.settrace(tracer)
            counts.append(allocated)
    finally:
        sys.settrace(tracer)
        gc.enable()
    return min(counts)
