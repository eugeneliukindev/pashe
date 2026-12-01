from __future__ import annotations

import math
import random
import time
from typing import TYPE_CHECKING, Final, final

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.options import Backoff

_JITTER: Final = 0.5  # a wait is cut by up to this share, so processes do not try again together


@final
class Retries:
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
