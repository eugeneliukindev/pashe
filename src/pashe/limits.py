"""Rate limits: the windows a limit counts calls in, and what a limit tells about a counted call.

What you make once stands in pashe itself, as RateLimiter, which counts them; what you pass to it or get from it
stands here.
"""

from __future__ import annotations

__all__ = ["FixedWindow", "Limit", "RateLimitState", "SlidingWindow", "TokenBucket"]

from dataclasses import dataclass
from typing import TYPE_CHECKING, Self, final

from pashe._internal.checks import parse_int, parse_seconds, validate_positive
from pashe._internal.units import HOUR_SECONDS, MINUTE_SECONDS

if TYPE_CHECKING:
    from pashe.options import Duration


type Limit = SlidingWindow | FixedWindow | TokenBucket
"""A limit: a SlidingWindow, a FixedWindow or a TokenBucket."""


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
        return cls(calls=calls, per=MINUTE_SECONDS)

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
        return cls(calls=calls, per=HOUR_SECONDS)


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
        return cls(calls=calls, per=MINUTE_SECONDS, ban_for=ban_for)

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
        return cls(calls=calls, per=HOUR_SECONDS, ban_for=ban_for)

    @property
    def ban_seconds(self) -> float:
        """How long the first call over the limit blocks the key."""
        return self.ban_for or self.per


@final
@dataclass(frozen=True, slots=True, init=False)
class TokenBucket:
    """Allows ``calls`` calls per ``per`` seconds at an even pace, and a burst of up to ``burst`` at once.

    A full bucket holds burst tokens; a call takes as many as its cost, and the bucket gains one back
    every per / calls seconds. It stores one moment per key, when the bucket is full again (GCRA), and
    changes it by compare-and-set. Refused calls take nothing.

    Attributes:
        calls: how many calls pass per ``per`` seconds, over time.
        per: the seconds calls are counted over.
        burst: how many calls pass at once with a full bucket.

    Examples:
        >>> from pashe import RateLimiter
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.limits import TokenBucket
        >>> limiter = RateLimiter(MemoryBackend())
        >>> api = TokenBucket(calls=1, per=1, burst=2)
        >>> limiter.count(api, "user:ada").remaining
        1
        >>> limiter.count(api, "user:ada").remaining
        0
        >>> limiter.count(api, "user:ada")
        Traceback (most recent call last):
            ...
        pashe.errors.RateLimitedError: rate limited, retry after ...s
    """

    calls: int
    per: float
    burst: int

    def __init__(
        self,
        *,
        calls: int,
        per: Duration,
        burst: int | None = None,
    ) -> None:
        """Check the limit and keep per in seconds.

        Args:
            calls: how many calls pass per ``per``, 1 or more.
            per: seconds or a timedelta, more than 0.
            burst: how many calls pass at once, 1 or more; None means calls.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: calls, per or burst is not positive.
        """
        parse_int("TokenBucket.calls", calls, low=1, meaning="how many calls pass per per, 1 or more")
        seconds = parse_seconds("TokenBucket.per", per, "the seconds calls are counted over")
        validate_positive("TokenBucket.per", seconds, "the seconds calls are counted over, more than 0")
        if burst is not None:
            parse_int("TokenBucket.burst", burst, low=1, meaning="how many calls pass at once, 1 or more")

        object.__setattr__(self, "calls", calls)
        object.__setattr__(self, "per", seconds)
        object.__setattr__(self, "burst", calls if burst is None else burst)

    @classmethod
    def per_second(cls, calls: int, /, *, burst: int | None = None) -> Self:
        """Allow ``calls`` calls a second, and a burst of ``burst``.

        Args:
            calls: how many calls pass a second.
            burst: how many calls pass at once; None means calls.

        Returns:
            A token bucket that fills in one second.

        Raises:
            TypeError: calls or burst is not an int.
            InvalidOptionsError: calls or burst is not positive.

        Examples:
            >>> from pashe.limits import TokenBucket
            >>> TokenBucket.per_second(10, burst=50)
            TokenBucket(calls=10, per=1.0, burst=50)
        """
        return cls(calls=calls, per=1, burst=burst)

    @classmethod
    def per_minute(cls, calls: int, /, *, burst: int | None = None) -> Self:
        """Allow ``calls`` calls a minute, and a burst of ``burst``.

        Args:
            calls: how many calls pass a minute.
            burst: how many calls pass at once; None means calls.

        Returns:
            A token bucket that fills in one minute.

        Raises:
            TypeError: calls or burst is not an int.
            InvalidOptionsError: calls or burst is not positive.

        Examples:
            >>> from pashe.limits import TokenBucket
            >>> TokenBucket.per_minute(60, burst=10)
            TokenBucket(calls=60, per=60.0, burst=10)
        """
        return cls(calls=calls, per=MINUTE_SECONDS, burst=burst)

    @classmethod
    def per_hour(cls, calls: int, /, *, burst: int | None = None) -> Self:
        """Allow ``calls`` calls an hour, and a burst of ``burst``.

        Args:
            calls: how many calls pass an hour.
            burst: how many calls pass at once; None means calls.

        Returns:
            A token bucket that fills in one hour.

        Raises:
            TypeError: calls or burst is not an int.
            InvalidOptionsError: calls or burst is not positive.

        Examples:
            >>> from pashe.limits import TokenBucket
            >>> TokenBucket.per_hour(1000, burst=100)
            TokenBucket(calls=1000, per=3600.0, burst=100)
        """
        return cls(calls=calls, per=HOUR_SECONDS, burst=burst)

    @property
    def token_seconds(self) -> float:
        """The seconds the bucket takes to gain one token back."""
        return self.per / self.calls


@final
@dataclass(frozen=True, slots=True)
class RateLimitState:
    """What is left of a limit after a counted call, for headers such as ``RateLimit``.

    Attributes:
        calls: how many calls the limit allows per window; of a TokenBucket, its burst.
        remaining: how many more calls of cost 1 pass now.
        reset_after_seconds: seconds until the current window ends: of a FixedWindow, its counter; of
            a SlidingWindow, the fixed window it counts in; of a TokenBucket, until the bucket is full.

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
