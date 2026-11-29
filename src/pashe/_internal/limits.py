from __future__ import annotations

from typing import Final

from pashe._internal.checks import parse_int
from pashe.ratelimit import Limit

LIMIT: Final = Limit.__value__  # what isinstance checks a Limit as


def parse_cost(limit: Limit, cost: object) -> int:
    """How many calls of limit a call counts as: more than the limit allows would refuse it every time."""
    return parse_int(
        "cost",
        cost,
        low=1,
        high=limit.calls,
        meaning=f"a call must cost from 1 to the {limit.calls} calls of its limit",
    )
