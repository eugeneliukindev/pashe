"""What the decorators and a cache take: the groups of their options, and the values those take.

The groups of ``@cache(...)`` are Stale, Stampede, Load, Store and Negative, and Fallback is of a
cache. The values are what an option takes beyond a number or a str: XFetch for
Stampede.revalidate_early, Invalidation for invalidate_tags, and the types Duration, TTL and Tags.
A group left out takes its defaults; a duration is seconds, or a timedelta. A group checks its
options when it is made and raises InvalidOptionsError for options that cannot work together.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.checks import (
    FUNCTION,
    parse_positive_seconds,
    parse_seconds,
    validate_error_classes,
    validate_type,
)
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.backends import AsyncBackend, Backend

__all__ = [
    "TTL",
    "Duration",
    "Fallback",
    "Invalidation",
    "Load",
    "Negative",
    "Stale",
    "Stampede",
    "Store",
    "Tags",
    "XFetch",
]


_WINDOW: Final = "a window"  # what a window of Stale is, in its errors

type Duration = float | timedelta
"""A span of time: seconds, or a timedelta."""

type TTL = Duration | Callable[[Any], Duration]
"""How long a result is fresh: a Duration, or a function of the result that returns one."""

type Tags = list[str] | tuple[str, ...]
"""Tags, or their templates in a decorator, such as ``["users", "user:{user_id}"]``: a list or a
tuple, as a str would split into one tag per letter."""


@final
@dataclass(frozen=True, slots=True, init=False)
class Stale:
    """How long after its TTL a stale result still answers, and in which cases; 0 turns a window off.

    Attributes:
        while_revalidate: seconds a stale result answers at once while one caller reloads it in
            the background (RFC 5861).
        if_error: seconds a stale result answers an error of the function of if_error_on (RFC 5861).
        if_error_on: the errors of the function if_error answers.
        if_slow: seconds a stale result answers a function slower than slow_after, while the load
            goes on in the background.
        slow_after: how long a call waits for the function before the stale result answers it, in
            seconds; more than 0 once if_slow is.
        revalidate_for: the longest a reload in the background runs, in seconds: a slower one is
            cancelled on the async side and goes to on_error, while the result stays stale; a thread
            cannot be cancelled, so the sync side lets it run out. As long, the reloads of its key by
            other processes wait, should the process that reloads it die.

    Examples:
        >>> from pashe.options import Stale
        >>> Stale(while_revalidate=30, if_error=600, if_error_on=(ConnectionError,))
        Stale(while_revalidate=30.0, if_error=600.0, if_error_on=(<class 'ConnectionError'>,), if_slow=0.0, slow_after=0.0, revalidate_for=60.0)
        >>> Stale(if_slow=30, slow_after=0.5).slow_after
        0.5
    """

    while_revalidate: float
    if_error: float
    if_error_on: tuple[type[Exception], ...]
    if_slow: float
    slow_after: float
    revalidate_for: float

    def __init__(
        self,
        *,
        while_revalidate: Duration = 0,
        if_error: Duration = 0,
        if_error_on: tuple[type[Exception], ...] = (Exception,),
        if_slow: Duration = 0,
        slow_after: Duration = 0,
        revalidate_for: Duration = 60,
    ) -> None:
        """Check the windows and keep them in seconds.

        Args:
            while_revalidate: seconds or a timedelta.
            if_error: seconds or a timedelta.
            if_error_on: the errors of the function it answers; every Exception by default.
            if_slow: seconds or a timedelta.
            slow_after: seconds or a timedelta.
            revalidate_for: seconds or a timedelta, more than 0.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: a window is negative, if_error_on names errors while if_error is 0,
                or one of if_slow and slow_after is set without the other.
        """
        validate_error_classes("Stale.if_error_on", if_error_on)
        if_error = parse_seconds("Stale.if_error", if_error, _WINDOW)
        if_slow = parse_seconds("Stale.if_slow", if_slow, _WINDOW)
        slow_after = parse_seconds("Stale.slow_after", slow_after, "how long a call waits for the function")
        if if_error_on != (Exception,) and not if_error:
            msg = "Stale.if_error_on names errors and Stale.if_error is 0: set how long the stale result answers them"
            raise InvalidOptionsError(msg)
        if bool(if_slow) != bool(slow_after):
            msg = (
                f"Stale.if_slow is {if_slow:g} and Stale.slow_after is {slow_after:g}: set both, how long the stale"
                " result answers a slow function and how long a call waits for it"
            )
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "while_revalidate", parse_seconds("Stale.while_revalidate", while_revalidate, _WINDOW))
        object.__setattr__(self, "if_error", if_error)
        object.__setattr__(self, "if_error_on", if_error_on)
        object.__setattr__(self, "if_slow", if_slow)
        object.__setattr__(self, "slow_after", slow_after)
        object.__setattr__(
            self,
            "revalidate_for",
            parse_positive_seconds("Stale.revalidate_for", revalidate_for, "the longest a reload runs"),
        )


@final
@enum.unique
class Invalidation(enum.Enum):
    """How invalidate_tags makes the results of a tag old."""

    HARD = "hard"
    """A miss at once: the next call loads, and waits for it."""
    SOFT = "soft"
    """Stale at once: within Stale.while_revalidate a call answers at once while one reload runs
    in the background, so a hot tag invalidated sends no stampede to the source; a function with
    no while_revalidate takes it as HARD."""


@final
@dataclass(frozen=True, slots=True, init=False)
class XFetch:
    """Probabilistic early expiration (Vattani et al., VLDB 2015): when a fresh result reloads.

    A call reloads it in the background with a chance that grows as its TTL comes close, sooner
    the longer its load took, so a key read often reloads once, at a moment no two processes share.

    Attributes:
        beta: how early: 1 is as the paper says, more reloads earlier.

    Examples:
        >>> from pashe.options import Stampede, XFetch
        >>> Stampede(revalidate_early=XFetch(beta=1))
        Stampede(share_loads=True, lock_for=0.0, revalidate_early=XFetch(beta=1.0), jitter=0.0)
    """

    beta: float

    def __init__(self, *, beta: float = 1) -> None:
        """Check beta.

        Args:
            beta: more than 0.

        Raises:
            TypeError: beta is not a number.
            InvalidOptionsError: beta is not positive.
        """
        validate_type("XFetch.beta", beta, int | float)
        if beta <= 0:
            msg = f"XFetch.beta is {beta!r}: more than 0, 1 as the paper says"
            raise InvalidOptionsError(msg)
        object.__setattr__(self, "beta", float(beta))


@final
@dataclass(frozen=True, slots=True, init=False)
class Stampede:
    """How the callers of a key share its loads, and when its loads come, so they do not all ask the source at once.

    The options go from the nearest protection to the widest: the calls of one process, every
    process, the time before a TTL ends, and the TTLs of many keys.

    Attributes:
        share_loads: concurrent calls of one key in this process share one lookup and one
            load. They then get the same object: copy a result before you change it.
        lock_for: when positive, a missing key loads under a lock in the backend: one caller
            loads, the others wait and take its result. It is the longest the lock is held, in
            seconds, so a holder that dies frees it.
        revalidate_early: when a fresh result reloads in the background, so a key read often never
            goes stale: seconds before its TTL ends, or XFetch, which picks the moment from how
            long the load took; 0 turns it off. A number must be shorter than a fixed ttl less
            its jitter; a ttl from a function shorter than it reloads on every call.
        jitter: spreads TTLs randomly by up to this share, from 0 to less than 1, so entries
            stored together do not expire together: 0.1 means +-10%; the TTL of Negative too.

    Examples:
        >>> from pashe.options import Stampede
        >>> Stampede(lock_for=5, revalidate_early=10, jitter=0.1)
        Stampede(share_loads=True, lock_for=5.0, revalidate_early=10.0, jitter=0.1)
    """

    share_loads: bool
    lock_for: float
    revalidate_early: float | XFetch
    jitter: float

    def __init__(
        self,
        *,
        share_loads: bool = True,
        lock_for: Duration = 0,
        revalidate_early: Duration | XFetch = 0,
        jitter: float = 0,
    ) -> None:
        """Check the options and keep the durations in seconds.

        Args:
            share_loads: whether concurrent calls of a key share one load.
            lock_for: seconds or a timedelta.
            revalidate_early: seconds or a timedelta, or XFetch.
            jitter: a share from 0 to less than 1.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: lock_for or revalidate_early is negative, or jitter is not from 0
                to less than 1.
        """
        validate_type("Stampede.share_loads", share_loads, bool)
        lock_for = parse_seconds("Stampede.lock_for", lock_for, "0 turns the lock off, more holds it that long")
        if not isinstance(revalidate_early, XFetch):
            revalidate_early = parse_seconds(
                "Stampede.revalidate_early", revalidate_early, "0 turns it off, more reloads that long before the TTL"
            )
        validate_type("Stampede.jitter", jitter, int | float)
        if not 0 <= jitter < 1:
            msg = f"Stampede.jitter is {jitter!r}: a share from 0 to less than 1, such as 0.1 for +-10%"
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "share_loads", share_loads)
        object.__setattr__(self, "lock_for", lock_for)
        object.__setattr__(self, "revalidate_early", revalidate_early)
        object.__setattr__(self, "jitter", float(jitter))


@final
@dataclass(frozen=True, slots=True, init=False)
class Load:
    """How much a load may cost the source: how many run at once, and how long a call waits for one.

    Attributes:
        max_at_once: how many loads of the function may run at once in this process, for every
            key; 0 means no limit. A call over it waits for a place; when a stale result can
            answer it, that result answers at once instead, and the hooks hear an OverloadedError.
        timeout: the longest a call waits for its load, in seconds, its wait for a place under
            max_at_once counted; past it the load is cancelled and raises LoadTimeoutError, which
            Stale.if_error may answer. 0 sets no limit. Cache refuses one: a def load cannot be
            stopped in its thread.

    Examples:
        >>> from pashe.options import Load
        >>> Load(max_at_once=10, timeout=2)
        Load(max_at_once=10, timeout=2.0)
    """

    max_at_once: int
    timeout: float

    def __init__(self, *, max_at_once: int = 0, timeout: Duration = 0) -> None:
        """Check the options and keep timeout in seconds.

        Args:
            max_at_once: 0 or more.
            timeout: seconds or a timedelta, 0 or more.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: max_at_once or timeout is negative.
        """
        validate_type("Load.max_at_once", max_at_once, int)
        if max_at_once < 0:
            msg = f"Load.max_at_once is {max_at_once}: 0 means no limit, more is the limit"
            raise InvalidOptionsError(msg)
        timeout = parse_seconds("Load.timeout", timeout, "0 is no limit, more cancels a load past it")

        object.__setattr__(self, "max_at_once", max_at_once)
        object.__setattr__(self, "timeout", timeout)


@final
@dataclass(frozen=True, slots=True, init=False)
class Negative:
    """Negative caching: errors of the function that mean "there is no such data", kept as the answer for a while.

    The source is not asked again for what it does not have. The cached function raises
    NotFoundError then, with the error of the function as its cause when it loaded; a stale result never
    hides it. By default no error is kept: Negative() turns it off.

    Attributes:
        on: the errors of the function that mean "not found", such as ``(UserNotFoundError,)``.
        ttl: how long a "not found" is kept, in seconds; positive once on names an error.

    Examples:
        >>> from pashe.options import Negative
        >>> Negative(on=(LookupError,), ttl=30)
        Negative(on=(<class 'LookupError'>,), ttl=30.0)
    """

    on: tuple[type[Exception], ...]
    ttl: float

    def __init__(self, *, on: tuple[type[Exception], ...] = (), ttl: Duration = 0) -> None:
        """Check the options and keep ttl in seconds.

        Args:
            on: the errors of the function that mean "not found".
            ttl: seconds or a timedelta.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: ttl is negative, on names errors without a positive ttl, or ttl is
                set without errors in on.
        """
        validate_error_classes("Negative.on", on)
        seconds = parse_seconds("Negative.ttl", ttl, "how long a not found is kept")
        if on and not seconds:
            msg = f"Negative.on names {len(on)} errors and Negative.ttl is 0: set how long a not found is kept"
            raise InvalidOptionsError(msg)
        if seconds and not on:
            msg = "Negative.ttl is set and Negative.on is empty: name the errors of the function, such as (UserNotFoundError,)"
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "on", on)
        object.__setattr__(self, "ttl", seconds)


@final
@dataclass(frozen=True, slots=True, init=False)
class Store:
    """Which loaded results are stored; by default every one.

    Attributes:
        when: stores a result only if it returns true, such as ``lambda user: user.active``.
        slower_than: stores only results whose load took at least this many seconds.
        max_bytes: stores only results whose payload, encoded and compressed, takes at most this
            many bytes, so one huge result evicts no others; None stores any size.

    Examples:
        >>> from pashe.options import Store
        >>> Store(slower_than=0.05, max_bytes=512 * 1024)
        Store(when=None, slower_than=0.05, max_bytes=524288)
    """

    when: Callable[[Any], bool] | None
    slower_than: float
    max_bytes: int | None

    def __init__(
        self,
        *,
        when: Callable[[Any], bool] | None = None,
        slower_than: Duration = 0,
        max_bytes: int | None = None,
    ) -> None:
        """Check the options and keep slower_than in seconds.

        Args:
            when: a function of the result, or None to store every one.
            slower_than: seconds or a timedelta.
            max_bytes: 1 or more, or None.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: slower_than is negative, or max_bytes is under 1.
        """
        validate_type("Store.when", when, FUNCTION | None)
        validate_type("Store.max_bytes", max_bytes, int | None)
        if max_bytes is not None and max_bytes < 1:
            msg = f"Store.max_bytes is {max_bytes}: the largest payload stored, 1 byte or more"
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "when", when)
        object.__setattr__(
            self,
            "slower_than",
            parse_seconds("Store.slower_than", slower_than, "0 stores every result, more stores slow loads only"),
        )
        object.__setattr__(self, "max_bytes", max_bytes)


@final
@dataclass(frozen=True, slots=True, init=False)
class Fallback[B: Backend | AsyncBackend]:
    """Where a cache keeps the results it loads while its backend fails, and for how long.

    The source then gets one load per key and cache instead of one per call. No invalidation
    reaches a result there while the backend is down, so it stays at most ttl, and never past its
    own TTL.

    Attributes:
        backend: where the results are kept, usually a memory backend of the side of the cache.
        ttl: the longest a result stays there, in seconds.

    Examples:
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Fallback
        >>> fallback = Fallback(MemoryBackend(max_entries=1000), ttl=60)
    """

    backend: B
    ttl: float

    def __init__(self, backend: B, *, ttl: Duration = 30) -> None:
        """Check the options and keep ttl in seconds.

        Args:
            backend: where the results are kept.
            ttl: seconds or a timedelta, more than 0.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: ttl is not positive.
        """
        object.__setattr__(self, "backend", backend)
        object.__setattr__(
            self, "ttl", parse_positive_seconds("Fallback.ttl", ttl, "the longest a result stays in the fallback")
        )
