"""What a cache tells about itself, for metrics and logs: the hooks it calls, and what they get."""

from __future__ import annotations

import collections
import enum
import logging
import threading
from dataclasses import dataclass
from typing import Literal, final, override

__all__ = [
    "CacheStatus",
    "CallEvent",
    "CallStats",
    "CircuitEvent",
    "ErrorEvent",
    "Hook",
    "LoggingHook",
    "NearClearEvent",
    "NearReadEvent",
    "Operation",
    "RateLimitEvent",
    "StatsHook",
]


@enum.unique
class CacheStatus(enum.StrEnum):
    """How a call of a cached function was answered."""

    HIT = "hit"
    """A fresh stored result."""
    MISS = "miss"
    """The function ran."""
    STALE_WHILE_REVALIDATE = "stale-while-revalidate"
    """A stale result, answered while it is refreshed in the background."""
    STALE_IF_ERROR = "stale-if-error"
    """A stale result, answered instead of an error of the function."""
    STALE_IF_SLOW = "stale-if-slow"
    """A stale result, answered because the function was slow; the load goes on in the background."""
    NOT_FOUND = "not-found"
    """A cached "not found"."""
    FALLBACK = "fallback"
    """A result stored in the fallback backend of the cache, answered while the backend fails."""


@enum.unique
class Operation(enum.StrEnum):
    """What a cache was doing when an error it worked around came: a label for metrics."""

    GET = "get"
    """A read of the backend: the fallback is asked, then the function runs."""
    GET_MANY = "get_many"
    """A read of the backend for a batch: the fallback is asked, then the function runs."""
    SET = "set"
    """A write to the backend: the fallback stores it, or nothing does."""
    SET_MANY = "set_many"
    """A write to the backend for a batch: the fallback stores it, or nothing does."""
    FALLBACK_GET = "fallback_get"
    """A read of the fallback, while the backend fails: the function runs."""
    FALLBACK_SET = "fallback_set"
    """A write to the fallback, while the backend fails: nothing is stored."""
    LOAD_LOCK = "load_lock"
    """Taking the lock of a load, as Stampede.lock_ttl does: it loads without the lock."""
    REFRESH_LOCK = "refresh_lock"
    """Taking the lock of a refresh in the background: no refresh runs, and a call of Stale.if_slow loads without it."""
    RELEASE_LOCK = "release_lock"
    """Releasing a lock: it ends with its TTL."""
    ENCODE = "encode"
    """Encoding a result: it is not stored."""
    DECODE = "decode"
    """Decoding a stored result: it is a miss."""
    TTL = "ttl"
    """Computing the TTL of a result from it: a negative one is not stored."""
    LOAD = "load"
    """A load that failed: a stale result answered instead of its error."""
    REFRESH = "refresh"
    """A refresh in the background: the old result stays."""
    RATE_LIMIT = "rate_limit"
    """Counting a call of a rate limit, with fail_open: it is let through uncounted."""
    RATE_LIMIT_REFUSAL = "rate_limit_refusal"
    """Writing what a refused call leaves, such as taking its count back or starting a ban: it is refused all the same."""
    PUBLISH = "publish"
    """Telling the other near caches through the bus which keys changed: their copies stay up to local_ttl."""
    SUBSCRIBE = "subscribe"
    """Being subscribed to the bus: until it is again, the near cache has no copies."""
    INVALIDATE = "invalidate"
    """Invalidating the tags of cache.invalidates after a write: their results stay up to their TTL."""


@final
@dataclass(frozen=True, slots=True)
class CallStats:
    """How the calls of one cached function were answered, as StatsHook counted them.

    Attributes:
        statuses: how many calls each status answered; a status no call had is absent.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.hooks import StatsHook
        >>> stats = StatsHook()
        >>> cache = Cache(MemoryBackend(), hooks=[stats])
        >>> @cache(ttl=60, key="user:{user_id}")
        ... def get_user(user_id: int) -> str:
        ...     return "ada"
        >>> [get_user(1) for _ in range(4)]
        ['ada', 'ada', 'ada', 'ada']
        >>> (calls,) = stats.stats().values()
        >>> calls.statuses
        {<CacheStatus.MISS: 'miss'>: 1, <CacheStatus.HIT: 'hit'>: 3}
        >>> calls.calls, calls.hit_ratio
        (4, 0.75)
    """

    statuses: dict[CacheStatus, int]

    @property
    def calls(self) -> int:
        """Every call counted."""
        return sum(self.statuses.values())

    @property
    def hit_ratio(self) -> float:
        """The share of the calls answered without a load of the function, stale ones too; 0 with no call."""
        loads = self.statuses.get(CacheStatus.MISS, 0)
        return (self.calls - loads) / self.calls if self.calls else 0


@final
@dataclass(frozen=True, slots=True)
class CallEvent:
    """How one call of a cached function, or one key of a batch, was answered.

    Attributes:
        name: the module and the qualified name of the cached function, such as
            ``app.users.get_user``, or the name of cache.values: a label for metrics, the same
            for every call of it.
        key: the key of the call with the prefix of the cache, as the backend stores it.
        status: how the call was answered.
        load_seconds: seconds the function ran for this call; 0 when it did not run.
        fresh_seconds_left: seconds the result of the call stays fresh from the call, negative for a
            stale answer; None when no result is stored.
        tags: the tags of the call, as invalidate_tags takes them, such as ``("user:1",)``.
        stale_while_revalidate_seconds: Stale.while_revalidate of the function: how long past its
            TTL its result still answers while it refreshes.
        stale_if_error_seconds: Stale.if_error of the function: how long past its TTL its result
            still answers when a load fails.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.hooks import Hook
        >>> events = []
        >>> class Record(Hook):
        ...     def on_call(self, event: CallEvent, /) -> None:
        ...         events.append(event)
        >>> cache = Cache(MemoryBackend(), prefix="app:", hooks=[Record()])
        >>> @cache(ttl=60, key="user:{user_id}")
        ... def get_user(user_id: int) -> int:
        ...     return user_id
        >>> get_user(1), get_user(1)
        (1, 1)
        >>> [(event.name.rpartition(".")[2], event.key, event.status.value) for event in events]
        [('get_user', 'app:user:1', 'miss'), ('get_user', 'app:user:1', 'hit')]
    """

    name: str
    key: str
    status: CacheStatus
    load_seconds: float
    fresh_seconds_left: float | None
    tags: tuple[str, ...] = ()
    stale_while_revalidate_seconds: float = 0
    stale_if_error_seconds: float = 0


@final
@dataclass(frozen=True, slots=True)
class ErrorEvent:
    """An error the cache worked around instead of raising it, and where.

    Attributes:
        operation: what the cache was doing.
        key: the key it was doing it with: of a cache, with its prefix, as the backend stores it, and
            as a near cache names it too, a failure for each tag of an invalidation; of locks and a rate
            limiter, as the lock or count was given it; "" for a batch and for subscribing to a bus.
        error: the error: a PasheError of the cache, or the one the function raised, as it raised it.

    Examples:
        Count failures for metrics by labels of few values, never by the key:

        >>> import collections
        >>> from pashe.errors import BackendError
        >>> from pashe.hooks import ErrorEvent, Operation
        >>> errors = collections.Counter()
        >>> event = ErrorEvent(Operation.GET, "user:1", BackendError("redis is down"))
        >>> errors[event.operation.value, event.error_type] += 1
        >>> errors
        Counter({('get', 'pashe.errors.BackendError'): 1})
    """

    operation: Operation
    key: str
    error: Exception

    @property
    def error_type(self) -> str:
        """The class of the error with its module, such as ``"pashe.errors.BackendError"``: a label for metrics."""
        kind = type(self.error)
        return f"{kind.__module__}.{kind.__qualname__}"


@final
@dataclass(frozen=True, slots=True)
class RateLimitEvent:
    """What a rate limit decided of a call it counted.

    Attributes:
        key: what the limit counts, as count of the rate limiter was given it, such as ``"ip:203.0.113.7"``: for
            logs; too many values for a label of metrics.
        allowed: whether the call went through; False when it raised RateLimitedError.

    Examples:
        >>> from pashe.hooks import RateLimitEvent
        >>> RateLimitEvent("ip:203.0.113.7", allowed=False).label
        'refused'
    """

    key: str
    allowed: bool

    @property
    def label(self) -> Literal["allowed", "refused"]:
        """``"allowed"`` or ``"refused"``: a label for metrics."""
        return "allowed" if self.allowed else "refused"


@final
@dataclass(frozen=True, slots=True)
class NearReadEvent:
    """One read of a near cache: get, or get_many with every key it was asked.

    Attributes:
        from_local: how many keys its copies in memory answered.
        from_shared: how many keys it read from the shared backend, found or not.

    Examples:
        The first read of a key goes to the shared backend, the next one its copy answers:

        >>> from pashe.backends import MemoryBackend, NearCacheBackend, SQLiteBackend
        >>> from pashe.hooks import Hook, NearReadEvent
        >>> class PrintRead(Hook):
        ...     def on_near_read(self, event: NearReadEvent, /) -> None:
        ...         print(event)
        >>> shared = SQLiteBackend(":memory:")
        >>> shared.set("user:1", b"ada", ttl=60)
        >>> near = NearCacheBackend(MemoryBackend(), shared, hooks=[PrintRead()])
        >>> near.get("user:1")
        NearReadEvent(from_local=0, from_shared=1)
        b'ada'
        >>> near.get("user:1")
        NearReadEvent(from_local=1, from_shared=0)
        b'ada'
        >>> near.close()
    """

    from_local: int
    from_shared: int

    @property
    def sources(self) -> dict[Literal["local", "shared"], int]:
        """The keys each source answered, ``"local"`` and ``"shared"``, without a source that answered none.

        Examples:
            >>> from pashe.hooks import NearReadEvent
            >>> NearReadEvent(from_local=2, from_shared=0).sources
            {'local': 2}
        """
        counts: dict[Literal["local", "shared"], int] = {"local": self.from_local, "shared": self.from_shared}
        return {source: count for source, count in counts.items() if count}


@final
@dataclass(frozen=True, slots=True)
class NearClearEvent:
    """A near cache dropped every copy: it subscribed to its bus, or messages of the bus may have been lost.

    It has no fields yet; one added later reaches a hook of yours without a change to it.
    """


@final
@dataclass(frozen=True, slots=True)
class CircuitEvent:
    """The Breaker of a backend opened or closed.

    Attributes:
        open: True when it opened: every call skips the backend for a while, as if it failed;
            False when it closed, as the backend answered again.
        failures: the failures in a row that opened it; 0 when it closed.

    Examples:
        >>> from pashe.breakers import CircuitBreaker
        >>> from pashe.errors import BackendError
        >>> from pashe.hooks import CircuitEvent, Hook
        >>> class PrintCircuit(Hook):
        ...     def on_circuit(self, event: CircuitEvent, /) -> None:
        ...         print(event.state, event.failures)
        >>> now = 0.0
        >>> breaker = CircuitBreaker(max_failures=2, open_for=10, hooks=[PrintCircuit()], clock=lambda: now)
        >>> for _ in range(2):
        ...     try:
        ...         with breaker.guarding():
        ...             raise BackendError("redis is down")
        ...     except BackendError:
        ...         pass
        open 2

        Past open_for one call tries the backend, and its answer closes the breaker:

        >>> now = 11.0
        >>> with breaker.guarding():
        ...     pass
        closed 0
    """

    open: bool
    failures: int

    @property
    def state(self) -> Literal["open", "closed"]:
        """``"open"`` or ``"closed"``: a label for metrics."""
        return "open" if self.open else "closed"


class Hook:
    """What a cache, a near cache, locks and a rate limiter tell about themselves, for metrics and logs.

    Subclass it and override what you need.

    Every method does nothing unless a subclass overrides it, so a hook written today keeps working
    when pashe tells of more. Each calls the hooks it was given one after another, in the
    order it was given them, in the task or thread of the call. An error a hook raises is not
    caught: it is a bug of the hook, and goes up through the call it was raised in.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.hooks import Hook, CallEvent
        >>> class PrintStatus(Hook):
        ...     def on_call(self, event: CallEvent, /) -> None:
        ...         print(event.status.value)
        >>> cache = Cache(MemoryBackend(), hooks=[PrintStatus()])
        >>> @cache(ttl=60)
        ... def get_rate() -> float:
        ...     return 0.92
        >>> get_rate(), get_rate()
        miss
        hit
        (0.92, 0.92)
    """

    __slots__ = ()

    def on_call(self, event: CallEvent, /) -> None:
        """Take how a cached call, or one item of a batch, was answered; nothing by default.

        Args:
            event: the function, the key, the status and the seconds the function ran.
        """

    def on_error(self, event: ErrorEvent, /) -> None:
        """Take an error the cache works around instead of raising it; nothing by default.

        Such as a backend that fails while the source answers.

        Args:
            event: what the cache was doing, with which key, and the error.

        Examples:
            A result the codec cannot encode is not stored, and the call still answers:

            >>> from pashe import Cache
            >>> from pashe.backends import MemoryBackend
            >>> from pashe.hooks import ErrorEvent, Hook
            >>> class PrintError(Hook):
            ...     def on_error(self, event: ErrorEvent, /) -> None:
            ...         print(event.operation.value, event.key, event.error)
            >>> cache = Cache(MemoryBackend(), hooks=[PrintError()])
            >>> @cache(ttl=60, key="roles:{user_id}")
            ... def get_roles(user_id: int) -> dict:
            ...     return {"roles": {"admin"}}
            >>> get_roles(1)
            encode roles:1 cannot encode dict as JSON
            {'roles': {'admin'}}
        """

    def on_rate_limit(self, event: RateLimitEvent, /) -> None:
        """Take a call a rate limit counted: let through or refused; nothing by default.

        A call a failing backend let through uncounted goes to on_error instead.

        Args:
            event: the key of the limit, and whether the call went through.

        Examples:
            >>> from pashe import RateLimiter
            >>> from pashe.backends import MemoryBackend
            >>> from pashe.hooks import Hook, RateLimitEvent
            >>> from pashe.limits import FixedWindow
            >>> class PrintDecision(Hook):
            ...     def on_rate_limit(self, event: RateLimitEvent, /) -> None:
            ...         print(event.key, event.label)
            >>> limiter = RateLimiter(MemoryBackend(), hooks=[PrintDecision()])
            >>> login = FixedWindow(calls=1, per=60)
            >>> state = limiter.count(login, "login:ada@example.com")
            login:ada@example.com allowed
            >>> limiter.count(login, "login:ada@example.com")
            Traceback (most recent call last):
                ...
            pashe.errors.RateLimitedError: rate limited, retry after ...
        """

    def on_near_read(self, event: NearReadEvent, /) -> None:
        """Take a event of a near cache given the hook: how much its copies answered; nothing by default.

        Args:
            event: the keys its copies answered, and the keys it event from the shared backend.
        """

    def on_near_clear(self, event: NearClearEvent, /) -> None:
        """Take that a near cache given the hook dropped every copy; nothing by default.

        It does when it subscribes to its bus, and whenever messages of the bus may have
        been lost: often, its copies answer seldom.
        """

    def on_circuit(self, event: CircuitEvent, /) -> None:
        """Take that the Breaker of a backend opened or closed; nothing by default.

        Args:
            event: whether it opened, skipping the backend, or closed as the backend answered again.
        """


@final
class LoggingHook(Hook):
    """A hook that logs every error a cache works around, as a warning with its traceback.

    A cache raises no such error, so without this hook, or an on_error of yours, no one sees a
    backend that is down. Each record has the extra fields pashe_operation and pashe_key, for
    structured logs. While a backend is down every cached call logs one: filter or rate them in
    the logging of the application if that is too many.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> import logging
        >>> from pashe.hooks import LoggingHook
        >>> class PrintRecord(logging.Handler):
        ...     def emit(self, record: logging.LogRecord) -> None:
        ...         print(record.levelname, record.getMessage(), record.pashe_operation, record.pashe_key)
        >>> logger = logging.getLogger("shop.cache")
        >>> logger.addHandler(PrintRecord())
        >>> cache = Cache(MemoryBackend(), hooks=[LoggingHook(logger=logger)])
        >>> @cache(ttl=60, key="roles:{user_id}")
        ... def get_roles(user_id: int) -> dict:
        ...     return {"roles": {"admin"}}
        >>> get_roles(1)
        WARNING pashe: encode 'roles:1': cannot encode dict as JSON encode roles:1
        {'roles': {'admin'}}
    """

    __slots__ = ("_logger",)

    def __init__(self, *, logger: logging.Logger | None = None) -> None:
        """Create the hook.

        Args:
            logger: where to log; by default the logger ``pashe``.
        """
        self._logger = logger or logging.getLogger("pashe")

    @override
    def on_error(self, event: ErrorEvent, /) -> None:
        self._logger.warning(
            "pashe: %s %r: %s",
            event.operation.value,
            event.key,
            event.error,
            exc_info=event.error,
            extra={"pashe_operation": event.operation.value, "pashe_key": event.key},
        )

    @override
    def on_circuit(self, event: CircuitEvent, /) -> None:
        if event.open:
            self._logger.warning("pashe: the backend failed %d times in a row: skipped for a while", event.failures)
        else:
            self._logger.info("pashe: the backend answers again")


@final
class StatsHook(Hook):
    """A hook that counts how the calls of each cached function were answered, in this process.

    For a hit ratio in development and in tests, with no metrics server: read ``stats()``.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.hooks import CacheStatus, StatsHook
        >>> stats = StatsHook()
        >>> cache = Cache(MemoryBackend(), hooks=[stats])
        >>> @cache(ttl=60)
        ... def get_user(user_id: int) -> int:
        ...     return user_id
        >>> get_user(1), get_user(1), get_user(1)
        (1, 1, 1)
        >>> [(name.rpartition(".")[2], round(calls.hit_ratio, 2)) for name, calls in stats.stats().items()]
        [('get_user', 0.67)]
    """

    __slots__ = ("_counts", "_lock")

    def __init__(self) -> None:
        """Create the hook, with nothing counted."""
        self._counts: dict[str, collections.Counter[CacheStatus]] = {}
        self._lock = threading.Lock()

    @override
    def on_call(self, event: CallEvent, /) -> None:
        with self._lock:
            self._counts.setdefault(event.name, collections.Counter())[event.status] += 1

    def stats(self) -> dict[str, CallStats]:
        """Return what was counted so far, by the name of each function, as CallEvent.name names it.

        Returns:
            A copy: the counts after it do not change it.

        Examples:
            >>> from pashe import Cache
            >>> from pashe.backends import MemoryBackend
            >>> from pashe.hooks import StatsHook
            >>> stats = StatsHook()
            >>> cache = Cache(MemoryBackend(), hooks=[stats])
            >>> @cache(ttl=60)
            ... def get_rate() -> float:
            ...     return 0.92
            >>> get_rate()
            0.92
            >>> before = stats.stats()
            >>> get_rate()
            0.92
            >>> [calls.calls for calls in before.values()], [calls.calls for calls in stats.stats().values()]
            ([1], [2])
        """
        with self._lock:
            return {function: CallStats(dict(counts)) for function, counts in self._counts.items()}

    def clear(self) -> None:
        """Forget every count, as between two tests.

        Examples:
            >>> from pashe import Cache
            >>> from pashe.backends import MemoryBackend
            >>> from pashe.hooks import StatsHook
            >>> stats = StatsHook()
            >>> cache = Cache(MemoryBackend(), hooks=[stats])
            >>> @cache(ttl=60)
            ... def get_rate() -> float:
            ...     return 0.92
            >>> get_rate()
            0.92
            >>> stats.clear()
            >>> stats.stats()
            {}
        """
        with self._lock:
            self._counts.clear()
