"""Rate limits: the windows a limit counts calls in, and what a limit tells about a counted call.

What you make once stands in pashe itself, as RateLimiter, which counts them; what you pass to it or get from it
stands here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Self, final

from pashe._internal.checks import parse_int, parse_seconds, validate_positive

if TYPE_CHECKING:
    from pashe.options import Duration

__all__ = ["FixedWindow", "Limit", "RateLimitState", "SlidingWindow"]

_MINUTE: Final = 60.0
_HOUR: Final = 3600.0

type Limit = SlidingWindow | FixedWindow
"""A limit: a SlidingWindow or a FixedWindow."""


@final
@dataclass(frozen=True, slots=True, init=False)
class SlidingWindow:
    """Allows about ``calls`` calls in any span of ``per`` seconds, counted in the backend.

    It keeps two counters per key, for the current and the last fixed window, and weighs the last
    one by how much of it still falls inside the sliding window. Refused calls are not counted.

    Attributes:
        calls: how many calls the window allows.
        per: the span of the window in seconds.

    Examples:
        >>> from pashe import RateLimiter
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.limits import SlidingWindow
        >>> limiter = RateLimiter(MemoryBackend())
        >>> searches = SlidingWindow(calls=2, per=60)
        >>> limiter.count(searches, "ip:203.0.113.7").remaining
        1
        >>> limiter.count(searches, "ip:203.0.113.7").remaining
        0
        >>> limiter.count(searches, "ip:203.0.113.7")
        Traceback (most recent call last):
            ...
        pashe.errors.RateLimitedError: rate limited, retry after ...s
    """

    calls: int
    per: float

    def __init__(self, *, calls: int, per: Duration) -> None:
        """Check the limit and keep per in seconds.

        Args:
            calls: how many calls the window allows, 1 or more.
            per: seconds or a timedelta, more than 0.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: calls or per is not positive.
        """
        parse_int("SlidingWindow.calls", calls, low=1, meaning="how many calls the window allows, 1 or more")
        seconds = parse_seconds("SlidingWindow.per", per, "the span of the window")
        validate_positive("SlidingWindow.per", seconds, "the span of the window, more than 0 seconds")

        object.__setattr__(self, "calls", calls)
        object.__setattr__(self, "per", seconds)

    @classmethod
    def per_second(cls, calls: int, /) -> Self:
        """Allow ``calls`` calls in any second.

        Args:
            calls: how many calls the window allows.

        Returns:
            A sliding window of one second.

        Raises:
            TypeError: calls is not an int.
            InvalidOptionsError: calls is not positive.

        Examples:
            >>> from pashe.limits import SlidingWindow
            >>> SlidingWindow.per_second(100)
            SlidingWindow(calls=100, per=1.0)
        """
        return cls(calls=calls, per=1)

    @classmethod
    def per_minute(cls, calls: int, /) -> Self:
        """Allow ``calls`` calls in any minute.

        Args:
            calls: how many calls the window allows.

        Returns:
            A sliding window of one minute.

        Raises:
            TypeError: calls is not an int.
            InvalidOptionsError: calls is not positive.

        Examples:
            >>> from pashe.limits import SlidingWindow
            >>> SlidingWindow.per_minute(100)
            SlidingWindow(calls=100, per=60.0)
        """
        return cls(calls=calls, per=_MINUTE)

    @classmethod
    def per_hour(cls, calls: int, /) -> Self:
        """Allow ``calls`` calls in any hour.

        Args:
            calls: how many calls the window allows.

        Returns:
            A sliding window of one hour.

        Raises:
            TypeError: calls is not an int.
            InvalidOptionsError: calls is not positive.

        Examples:
            >>> from pashe.limits import SlidingWindow
            >>> SlidingWindow.per_hour(100)
            SlidingWindow(calls=100, per=3600.0)
        """
        return cls(calls=calls, per=_HOUR)


@final
@dataclass(frozen=True, slots=True, init=False)
class FixedWindow:
    """Allows ``calls`` calls per window of ``per`` seconds that starts with the first call.

    The first call over the limit blocks the key for ``ban_for`` seconds.

    Attributes:
        calls: how many calls the window allows.
        per: the length of the window in seconds.
        ban_for: how long the first call over the limit blocks the key; None means ``per``.

    Examples:
        The call over the limit blocks the key for ban_for, not for what is left of the window.

        >>> from pashe import RateLimiter
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.limits import FixedWindow
        >>> limiter = RateLimiter(MemoryBackend())
        >>> logins = FixedWindow(calls=1, per=60, ban_for=300)
        >>> limiter.count(logins, "login:ada@example.com").remaining
        0
        >>> limiter.count(logins, "login:ada@example.com")
        Traceback (most recent call last):
            ...
        pashe.errors.RateLimitedError: rate limited, retry after 300.000s
    """

    calls: int
    per: float
    ban_for: float | None

    def __init__(
        self,
        *,
        calls: int,
        per: Duration,
        ban_for: Duration | None = None,
    ) -> None:
        """Check the limit and keep per and ban_for in seconds.

        Args:
            calls: how many calls the window allows, 1 or more.
            per: seconds or a timedelta, more than 0.
            ban_for: seconds or a timedelta, more than 0, or None.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: calls, per or ban_for is not positive.
        """
        parse_int("FixedWindow.calls", calls, low=1, meaning="how many calls the window allows, 1 or more")
        per_seconds = parse_seconds("FixedWindow.per", per, "the length of the window")
        validate_positive("FixedWindow.per", per_seconds, "the length of the window, more than 0 seconds")

        ban_seconds = None
        if ban_for is not None:
            ban_seconds = parse_seconds("FixedWindow.ban_for", ban_for, "how long a key is blocked")
            validate_positive(
                "FixedWindow.ban_for", ban_seconds, "more than 0 seconds, or None for the length of the window"
            )

        object.__setattr__(self, "calls", calls)
        object.__setattr__(self, "per", per_seconds)
        object.__setattr__(self, "ban_for", ban_seconds)

    @classmethod
    def per_second(cls, calls: int, /, *, ban_for: Duration | None = None) -> Self:
        """Allow ``calls`` calls per window of one second.

        Args:
            calls: how many calls the window allows.
            ban_for: how long the first call over the limit blocks the key; None means the window.

        Returns:
            A fixed window of one second.

        Raises:
            TypeError: calls is not an int.
            InvalidOptionsError: calls or ban_for is not positive.

        Examples:
            >>> from pashe.limits import FixedWindow
            >>> FixedWindow.per_second(5, ban_for=300)
            FixedWindow(calls=5, per=1.0, ban_for=300.0)
        """
        return cls(calls=calls, per=1, ban_for=ban_for)

    @classmethod
    def per_minute(cls, calls: int, /, *, ban_for: Duration | None = None) -> Self:
        """Allow ``calls`` calls per window of one minute.

        Args:
            calls: how many calls the window allows.
            ban_for: how long the first call over the limit blocks the key; None means the window.

        Returns:
            A fixed window of one minute.

        Raises:
            TypeError: calls is not an int.
            InvalidOptionsError: calls or ban_for is not positive.

        Examples:
            >>> from pashe.limits import FixedWindow
            >>> FixedWindow.per_minute(5, ban_for=300)
            FixedWindow(calls=5, per=60.0, ban_for=300.0)
        """
        return cls(calls=calls, per=_MINUTE, ban_for=ban_for)

    @classmethod
    def per_hour(cls, calls: int, /, *, ban_for: Duration | None = None) -> Self:
        """Allow ``calls`` calls per window of one hour.

        Args:
            calls: how many calls the window allows.
            ban_for: how long the first call over the limit blocks the key; None means the window.

        Returns:
            A fixed window of one hour.

        Raises:
            TypeError: calls is not an int.
            InvalidOptionsError: calls or ban_for is not positive.

        Examples:
            >>> from pashe.limits import FixedWindow
            >>> FixedWindow.per_hour(5, ban_for=300)
            FixedWindow(calls=5, per=3600.0, ban_for=300.0)
        """
        return cls(calls=calls, per=_HOUR, ban_for=ban_for)

    @property
    def ban_seconds(self) -> float:
        """How long the first call over the limit blocks the key."""
        return self.ban_for or self.per


@final
@dataclass(frozen=True, slots=True)
class RateLimitState:
    """What is left of a limit after a counted call, for headers such as ``RateLimit``.

    Attributes:
        calls: how many calls the limit allows per window.
        remaining: how many more calls of cost 1 pass now.
        reset_after_seconds: seconds until the current window ends: of a FixedWindow, its counter; of
            a SlidingWindow, the fixed window it counts in.

    Examples:
        >>> from pashe import RateLimiter
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.limits import FixedWindow
        >>> state = RateLimiter(MemoryBackend()).count(FixedWindow(calls=5, per=60), "login:ada")
        >>> state.calls, state.remaining
        (5, 4)
    """

    calls: int
    remaining: int
    reset_after_seconds: float
