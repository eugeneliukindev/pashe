"""The versions of tags both sides read: a soft invalidation keeps a version and adds its moment."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

from pashe._internal.units import MILLISECONDS_PER_SECOND

if TYPE_CHECKING:
    from collections.abc import Sequence

# after a letter no version holds: the moment of the soft invalidation, in milliseconds
_SOFT_MARK: Final = b"s"


def soft_version(version: bytes, now: float) -> bytes:
    """The version after a soft invalidation at now: the same, stale since now."""
    return version.partition(_SOFT_MARK)[0] + _SOFT_MARK + b"%d" % (now * MILLISECONDS_PER_SECOND)


def stale_since(stored: Sequence[bytes], current: Sequence[bytes]) -> float | None:
    """When an entry stored under the versions stored became stale by a soft invalidation.

    math.inf if no tag changed; None for an entry of another version, a miss.
    """
    if len(stored) != len(current):
        return None

    since = math.inf
    for old, new in zip(stored, current, strict=True):
        if old == new:
            continue
        version, _, moment = new.partition(_SOFT_MARK)
        if not moment or old.partition(_SOFT_MARK)[0] != version:
            return None
        since = min(since, int(moment) / MILLISECONDS_PER_SECOND)
    return since
