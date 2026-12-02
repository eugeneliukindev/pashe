"""What the decorators and a cache take: the groups of their options, and the values those take.

The groups of ``@cache(...)`` are Stale, Stampede, Load, Store and Negative, and Fallback is of a
cache, as Invalidation, with Backoff, is of a near cache. The values are what an option takes beyond a number or a str: IfError and IfSlow for Stale,
XFetch for Stampede.refresh_early, and the types Duration, TTL and Tags.
A group left out takes its defaults; a duration is seconds, or a timedelta. A group checks its
options when it is made and raises InvalidOptionsError for options that cannot work together.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.checks import (
    FUNCTION,
    parse_error_classes,
    parse_positive_seconds,
    parse_seconds,
    validate_type,
)
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.backends import AsyncBackend, Backend
    from pashe.buses import AsyncInvalidationBus, InvalidationBus

__all__ = [
    "TTL",
    "Backoff",
    "Duration",
    "Fallback",
    "IfError",
    "IfSlow",
    "Invalidation",
    "Load",
    "Negative",
    "Stale",
    "Stampede",
    "Store",
    "Tags",
    "XFetch",
]


_WINDOW: Final = "a window"

type Duration = float | timedelta
"""A span of time: seconds, or a timedelta.

Examples:
    Either form is kept as seconds:

    >>> from datetime import timedelta
    >>> from pashe.options import IfError
    >>> IfError(stale_for=timedelta(minutes=10)).stale_for, IfError(stale_for=600).stale_for
    (600.0, 600.0)
"""

type TTL = Duration | Callable[[Any], Duration]
"""How long a result is fresh: a Duration, or a function of the result that returns one.

Examples:
    A token kept until a minute before it expires:

    >>> from pashe import Cache
    >>> from pashe.backends import MemoryBackend
    >>> now = 0.0
    >>> cache = Cache(MemoryBackend(clock=lambda: now), clock=lambda: now)
    >>> @cache(ttl=lambda token: token["expires_in"] - 60, key="token")
    ... def get_token() -> dict[str, int]:
    ...     print("load")
    ...     return {"expires_in": 120}
    >>> get_token()["expires_in"]
    load
    120
    >>> now = 59.0
    >>> get_token()["expires_in"]
    120
    >>> now = 61.0
    >>> get_token()["expires_in"]
    load
    120
"""

type Tags = list[str] | tuple[str, ...]
"""Tags, or their templates in a decorator, such as ``["users", "user:{user_id}"]``: a list or a
tuple, as a str would split into one tag per letter.

Examples:
    >>> from pashe import Cache
    >>> from pashe.backends import MemoryBackend
    >>> cache = Cache(MemoryBackend())
    >>> decorator = cache(ttl=60, key="user:{user_id}", tags=("users", "user:{user_id}"))
    >>> cache(ttl=60, key="user:{user_id}", tags="users")
    Traceback (most recent call last):
        ...
    TypeError: tags must be list or tuple, not str
"""


@final
@dataclass(frozen=True, slots=True, init=False)
class IfError:
    """A stale result answers an error of the function (RFC 5861).

    Attributes:
        stale_for: seconds past its TTL a result answers.
        on: the errors of the function it answers; any other reaches the caller.

    Examples:
        >>> from pashe.options import IfError
        >>> IfError(stale_for=600, on=ConnectionError)
        IfError(stale_for=600.0, on=(<class 'ConnectionError'>,))
    """

    stale_for: float
    on: tuple[type[Exception], ...]

    def __init__(
        self,
        *,
        stale_for: Duration,
        on: type[Exception] | tuple[type[Exception], ...] = Exception,
    ) -> None:
        """Check the window and keep it in seconds.

        Args:
            stale_for: seconds or a timedelta, more than 0.
            on: the error of the function it answers, or a tuple of them; every Exception by default.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: stale_for is not positive.
        """
        errors = parse_error_classes("IfError.on", on)
        object.__setattr__(self, "stale_for", parse_positive_seconds("IfError.stale_for", stale_for, _WINDOW))
        object.__setattr__(self, "on", errors)


@final
@dataclass(frozen=True, slots=True, init=False)
class IfSlow:
    """A stale result answers when the function is slow, while the load goes on in the background.

    Attributes:
        stale_for: seconds past its TTL a result answers.
        after: how long a call waits for the function before the stale result answers it, in seconds.

    Examples:
        >>> from pashe.options import IfSlow
        >>> IfSlow(stale_for=300, after=1)
        IfSlow(stale_for=300.0, after=1.0)
    """

    stale_for: float
    after: float

    def __init__(
        self,
        *,
        stale_for: Duration,
        after: Duration,
    ) -> None:
        """Check the window and the wait, and keep them in seconds.

        Args:
            stale_for: seconds or a timedelta, more than 0.
            after: seconds or a timedelta, more than 0.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: stale_for or after is not positive.
        """
        object.__setattr__(self, "stale_for", parse_positive_seconds("IfSlow.stale_for", stale_for, _WINDOW))
        object.__setattr__(
            self,
            "after",
            parse_positive_seconds("IfSlow.after", after, "how long a call waits for the function"),
        )


@final
@dataclass(frozen=True, slots=True, init=False)
class Stale:
    """How long after its TTL a stale result still answers, and in which cases; every window is off by default.

    Attributes:
        while_revalidate: seconds a stale result answers at once while one caller refreshes it in
            the background (RFC 5861).
        if_error: when a stale result answers an error of the function; None for never.
        if_slow: when a stale result answers a slow function; None for never.
        refresh_for: the longest a refresh in the background runs, in seconds: a slower one is
            cancelled on the async side and goes to on_error, while the result stays stale; a thread
            cannot be cancelled, so the sync side lets it run out. As long, the refreshes of its key by
            other processes wait, should the process that refreshes it die.

    Examples:
        The last rate answers an outage of the rates API for 10 minutes after its TTL:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import IfError, Stale
        >>> now = 0.0
        >>> cache = Cache(MemoryBackend(clock=lambda: now), clock=lambda: now)
        >>> rates = iter([1.08])
        >>> stale = Stale(if_error=IfError(stale_for=600, on=ConnectionError))
        >>> @cache(ttl=60, key="rate:{currency}", stale=stale)
        ... def get_rate(currency: str) -> float:
        ...     for rate in rates:
        ...         return rate
        ...     raise ConnectionError("the rates API is down")
        >>> get_rate("EUR")
        1.08
        >>> now = 120.0
        >>> get_rate("EUR")
        1.08
        >>> now = 700.0
        >>> get_rate("EUR")
        Traceback (most recent call last):
            ...
        ConnectionError: the rates API is down
    """

    while_revalidate: float
    if_error: IfError | None
    if_slow: IfSlow | None
    refresh_for: float

    def __init__(
        self,
        *,
        while_revalidate: Duration = 0,
        if_error: IfError | None = None,
        if_slow: IfSlow | None = None,
        refresh_for: Duration = 60,
    ) -> None:
        """Check the windows and keep them in seconds.

        Args:
            while_revalidate: seconds or a timedelta.
            if_error: an IfError, or None to raise every error.
            if_slow: an IfSlow, or None to wait for every load.
            refresh_for: seconds or a timedelta, more than 0.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: while_revalidate is negative, or refresh_for is not positive.
        """
        validate_type("Stale.if_error", if_error, IfError | None)
        validate_type("Stale.if_slow", if_slow, IfSlow | None)
        object.__setattr__(self, "while_revalidate", parse_seconds("Stale.while_revalidate", while_revalidate, _WINDOW))
        object.__setattr__(self, "if_error", if_error)
        object.__setattr__(self, "if_slow", if_slow)
        object.__setattr__(
            self,
            "refresh_for",
            parse_positive_seconds("Stale.refresh_for", refresh_for, "the longest a refresh runs"),
        )


@final
@dataclass(frozen=True, slots=True, init=False)
class XFetch:
    """Probabilistic early expiration (Vattani et al., VLDB 2015): when a fresh result refreshes.

    A call refreshes it in the background with a chance that grows as its TTL comes close, sooner
    the longer its load took, so a key read often refreshes once, at a moment no two processes share.

    Attributes:
        beta: how early: 1 is as the paper says, more refreshes earlier.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Stampede, XFetch
        >>> cache = Cache(MemoryBackend())
        >>> @cache(ttl=300, key="rate:{currency}", stampede=Stampede(refresh_early=XFetch(beta=2)))
        ... def get_rate(currency: str) -> float:
        ...     return 1.08
        >>> get_rate("EUR")
        1.08
        >>> XFetch(beta=0)
        Traceback (most recent call last):
            ...
        pashe.errors.InvalidOptionsError: XFetch.beta is 0: more than 0, 1 as the paper says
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
        share_loads: concurrent calls of one key in this process share one read and one
            load. They then get the same object: copy a result before you change it.
        lock_for: when positive, a missing key loads under a lock in the backend: one caller
            loads, the others wait and take its result. It is the longest the lock is held, in
            seconds, so a holder that dies frees it.
        refresh_early: when a fresh result refreshes in the background, so a key read often never
            goes stale: seconds before its TTL ends, or XFetch, which picks the moment from how
            long the load took; 0 turns it off. A number must be shorter than a fixed ttl less
            its jitter; a ttl from a function shorter than it refreshes on every call.
        jitter: spreads TTLs randomly by up to this share, from 0 to less than 1, so entries
            stored together do not expire together: 0.1 means +-10%; the TTL of Negative too.

    Examples:
        A refresh before the TTL ends must fit into the TTL:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Stampede
        >>> cache = Cache(MemoryBackend())
        >>> decorator = cache(ttl=60, stampede=Stampede(refresh_early=10, jitter=0.1))
        >>> cache(ttl=10, stampede=Stampede(refresh_early=30))
        Traceback (most recent call last):
            ...
        pashe.errors.InvalidOptionsError: Stampede.refresh_early is 30 and ttl is 10: ...
    """

    share_loads: bool
    lock_for: float
    refresh_early: float | XFetch
    jitter: float

    def __init__(
        self,
        *,
        share_loads: bool = True,
        lock_for: Duration = 0,
        refresh_early: Duration | XFetch = 0,
        jitter: float = 0,
    ) -> None:
        """Check the options and keep the durations in seconds.

        Args:
            share_loads: whether concurrent calls of a key share one load.
            lock_for: seconds or a timedelta.
            refresh_early: seconds or a timedelta, or XFetch.
            jitter: a share from 0 to less than 1.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: lock_for or refresh_early is negative, or jitter is not from 0
                to less than 1.
        """
        validate_type("Stampede.share_loads", share_loads, bool)
        lock_for = parse_seconds("Stampede.lock_for", lock_for, "0 turns the lock off, more holds it that long")
        if not isinstance(refresh_early, XFetch):
            refresh_early = parse_seconds(
                "Stampede.refresh_early", refresh_early, "0 turns it off, more refreshes that long before the TTL"
            )
        validate_type("Stampede.jitter", jitter, int | float)
        if not 0 <= jitter < 1:
            msg = f"Stampede.jitter is {jitter!r}: a share from 0 to less than 1, such as 0.1 for +-10%"
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "share_loads", share_loads)
        object.__setattr__(self, "lock_for", lock_for)
        object.__setattr__(self, "refresh_early", refresh_early)
        object.__setattr__(self, "jitter", float(jitter))


@final
@dataclass(frozen=True, slots=True, init=False)
class Load:
    """How much a load may cost the source: how many run at once, and how long a call waits for one.

    Attributes:
        max_at_once: how many loads of the function may run at once in this process, for every
            key; 0 means no limit. A call over it waits for a place; when a stale result can
            answer it, that result answers at once instead, and the hooks hear an OverloadedError.
            Calls of the same function from inside its load, and from tasks the load started, wait
            for no place.
        timeout: the longest a call waits for its load, in seconds, its wait for a place under
            max_at_once counted; past it the load is cancelled and raises LoadTimeoutError, which
            Stale.if_error may answer. 0 sets no limit. Cache refuses one: a def load cannot be
            stopped in its thread.

    Examples:
        A timeout needs AsyncCache, and max_at_once works on both sides:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Load
        >>> cache = Cache(MemoryBackend())
        >>> decorator = cache(ttl=60, load=Load(max_at_once=10))
        >>> cache(ttl=60, load=Load(max_at_once=10, timeout=2))
        Traceback (most recent call last):
            ...
        pashe.errors.InvalidOptionsError: Load.timeout is 2: a def load cannot be stopped in its thread; ...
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
    hides it. By default no error is stored: Negative() turns it off.

    Attributes:
        ttl: how long a "not found" is kept, in seconds; positive once on names an error.
        on: the errors of the function that mean "not found".

    Examples:
        The second call asks the source nothing:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import NotFoundError
        >>> from pashe.options import Negative
        >>> class UserNotFoundError(LookupError):
        ...     pass
        >>> cache = Cache(MemoryBackend())
        >>> @cache(ttl=60, key="user:{user_id}", negative=Negative(ttl=30, on=UserNotFoundError))
        ... def get_user(user_id: int) -> dict[str, int]:
        ...     print("load", user_id)
        ...     raise UserNotFoundError(user_id)
        >>> for _ in range(2):
        ...     try:
        ...         get_user(7)
        ...     except NotFoundError as error:
        ...         print(error)
        load 7
        'user:7' was not found
        'user:7' was not found
    """

    ttl: float
    on: tuple[type[Exception], ...]

    def __init__(
        self,
        *,
        ttl: Duration = 0,
        on: type[Exception] | tuple[type[Exception], ...] = (),
    ) -> None:
        """Check the options and keep ttl in seconds.

        Args:
            ttl: seconds or a timedelta.
            on: the error of the function that means "not found", or a tuple of them.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: ttl is negative, on names errors without a positive ttl, or ttl is
                set without errors in on.
        """
        seconds = parse_seconds("Negative.ttl", ttl, "how long a not found is kept")
        errors = parse_error_classes("Negative.on", on)
        if errors and not seconds:
            msg = f"Negative.on names {len(errors)} errors and Negative.ttl is 0: set how long a not found is kept"
            raise InvalidOptionsError(msg)
        if seconds and not errors:
            msg = "Negative.ttl is set and Negative.on is empty: name the errors of the function, such as UserNotFoundError"
            raise InvalidOptionsError(msg)

        object.__setattr__(self, "ttl", seconds)
        object.__setattr__(self, "on", errors)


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
        An inactive user is loaded on every call, as it is never stored:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Store
        >>> cache = Cache(MemoryBackend())
        >>> @cache(ttl=60, key="user:{user_id}", store=Store(when=lambda user: user["active"]))
        ... def get_user(user_id: int) -> dict[str, int]:
        ...     print("load", user_id)
        ...     return {"id": user_id, "active": user_id == 1}
        >>> for user_id in (1, 1, 2, 2):
        ...     user = get_user(user_id)
        load 1
        load 2
        load 2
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

    The source then gets one load per key and process instead of one per call. No invalidation
    reaches a result there while the backend is down, so it stays at most ttl, and never past its
    own TTL.

    Attributes:
        backend: where the results are stored, usually a memory backend of the side of the cache.
        ttl: the longest a result stays there, in seconds.

    Examples:
        The fallback needs a backend of its own, as the backend of the cache fails with it:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Fallback
        >>> cache = Cache(MemoryBackend(), fallback=Fallback(MemoryBackend(max_entries=1000), ttl=60))
        >>> backend = MemoryBackend()
        >>> Cache(backend, fallback=Fallback(backend))
        Traceback (most recent call last):
            ...
        pashe.errors.InvalidOptionsError: Fallback.backend is the backend of the cache: ...
    """

    backend: B
    ttl: float

    def __init__(self, backend: B, *, ttl: Duration = 30) -> None:
        """Check the options and keep ttl in seconds.

        Args:
            backend: where the results are stored.
            ttl: seconds or a timedelta, more than 0.

        Raises:
            TypeError: an option is not of the type its annotation names.
            InvalidOptionsError: ttl is not positive.
        """
        object.__setattr__(self, "backend", backend)
        object.__setattr__(
            self, "ttl", parse_positive_seconds("Fallback.ttl", ttl, "the longest a result stays in the fallback")
        )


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
@dataclass(frozen=True, slots=True, init=False)
class Invalidation[B: InvalidationBus | AsyncInvalidationBus]:
    """How near caches tell each other which keys they changed: over a bus, and how it comes back to one it lost.

    Attributes:
        bus: carries the keys that changed, of the side of the near cache.
        resubscribe: how long the near cache waits before it subscribes again after it lost the bus.

    Examples:
        >>> from pashe.backends import MemoryBackend, NearCacheBackend
        >>> from pashe.contrib.redis import RedisBackend, RedisPubSubBus
        >>> from pashe.options import Backoff, Invalidation
        >>> from redis import Redis
        >>> client = Redis.from_url("redis://localhost:6379/0", socket_timeout=1)
        >>> near = NearCacheBackend(
        ...     MemoryBackend(max_entries=1000),
        ...     RedisBackend(client),
        ...     invalidation=Invalidation(RedisPubSubBus(client), resubscribe=Backoff(first=0.5, longest=10)),
        ... )
    """

    bus: B
    resubscribe: Backoff

    def __init__(self, bus: B, *, resubscribe: Backoff = Backoff()) -> None:  # noqa: WPS404 - frozen, safe to share
        """Check the options.

        Args:
            bus: carries the keys that changed.
            resubscribe: how long to wait; until it is subscribed again, the near cache has no copies and
                reads its shared backend.

        Raises:
            TypeError: an option is not of the type its annotation names.
        """
        validate_type("Invalidation.resubscribe", resubscribe, Backoff)

        object.__setattr__(self, "bus", bus)
        object.__setattr__(self, "resubscribe", resubscribe)
