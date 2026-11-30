"""The generations of tags: the number of each, and what it says of an entry stored under an older one."""

from __future__ import annotations

import enum
import random
from typing import Final, final

from pashe.options import Invalidation

# A generation is read as two numbers, such as 856716400446 and 000002 of 856716400446000002: how many hard
# invalidations, and how many soft ones after the last of them. A million soft ones count as a hard one.
_HARD_STEP: Final = 1_000_000
_STARTS: Final = 4_000_000_000_000  # a random start leaves room to count for a century below 2^63

type Generations = tuple[int, ...]


@final
class Validity(enum.Enum):
    # what the generations an entry was stored with say of it now
    VALID = enum.auto()
    INVALIDATED_SOFTLY = enum.auto()
    INVALIDATED = enum.auto()


def validity(stored: Generations, current: Generations) -> Validity:
    if stored == current:
        return Validity.VALID
    if [old // _HARD_STEP for old in stored] == [new // _HARD_STEP for new in current]:
        return Validity.INVALIDATED_SOFTLY
    return Validity.INVALIDATED


def invalidation_step(invalidation: Invalidation) -> int:
    """What an invalidation adds to the generation of a tag."""
    return 1 if invalidation is Invalidation.SOFT else _HARD_STEP


def random_start() -> int:
    """The first generation of a tag: not 0, or a counter that was evicted would count up to the old ones again."""
    return random.randrange(_STARTS) * _HARD_STEP  # noqa: S311 - apart from the generations before, not a secret
