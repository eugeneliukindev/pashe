"""How long to wait before trying again after a failure: the option, and the waits it gives one after another."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, final

from pashe._internal.checks import parse_positive_seconds
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.options import Duration

_JITTER: Final = 0.5  # a wait is cut by up to this share, so processes do not try again together


@final
@dataclass(frozen=True, slots=True, init=False)
class Backoff:
    """How long to wait before trying again after a failure: first, then twice as long each time, up to longest.

    Each wait is cut by up to a half at random, so the processes of a service do not try again
    together; once no failure came for twice longest, the waits start over from first.

    Attributes:
        first: the first wait, in seconds.
        longest: the longest wait, in seconds.

    Examples:
        >>> from datetime import timedelta
        >>> from pashe.options import Backoff
        >>> Backoff(first=0.5, longest=timedelta(minutes=1))
        Backoff(first=0.5, longest=60.0)
    """

    first: float
    longest: float

    def __init__(self, *, first: Duration = 1, longest: Duration = 30) -> None:
        """Check the waits and keep them in seconds.

        Args:
            first: seconds or a timedelta, more than 0.
            longest: seconds or a timedelta, first or more.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: a wait is not positive, or longest is shorter than first.
        """
        first = parse_positive_seconds("Backoff.first", first, "the first wait")
        longest = parse_positive_seconds("Backoff.longest", longest, "the longest wait")
        if longest < first:
            msg = f"Backoff.longest is {longest:g} and Backoff.first is {first:g}: the longest wait is first or more"
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "first", first)
        object.__setattr__(self, "longest", longest)


@final
class Delays:
    # The waits of a Backoff between tries that fail: each twice the last, up to the longest, and from the
    # first again after a calm, so the processes of a service do not hammer a server that is down.
    __slots__ = ("_backoff", "_clock", "_delay", "_failed_at")

    def __init__(self, backoff: Backoff, clock: Callable[[], float] = time.monotonic) -> None:
        self._backoff = backoff
        self._clock = clock

        self._delay: float = 0
        self._failed_at = -math.inf

    def next_delay(self) -> float:
        now = self._clock()
        calm = now - self._failed_at > 2 * self._backoff.longest
        self._delay = self._backoff.first if calm else min(self._delay * 2, self._backoff.longest)
        self._failed_at = now
        return self._delay * random.uniform(1 - _JITTER, 1)  # noqa: S311 - jitter, not a secret
