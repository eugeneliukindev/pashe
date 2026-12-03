from __future__ import annotations

from typing import Final

from pashe._internal.checks import parse_int
from pashe.limits import Limit, TokenBucket

LIMIT: Final = Limit.__value__


def parse_cost(limit: Limit, cost: object) -> int:
    """How many calls of limit a call counts as: more than the limit allows would refuse it every time."""
    most = limit.burst if isinstance(limit, TokenBucket) else limit.calls
    return parse_int(
        "cost",
        cost,
        low=1,
        high=most,
        meaning=f"a call must cost from 1 to the {most} calls of its limit",
    )
