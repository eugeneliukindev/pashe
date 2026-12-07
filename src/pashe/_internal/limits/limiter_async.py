from __future__ import annotations

import functools
import math
import time
import warnings
from typing import TYPE_CHECKING, Final, Protocol, Self, assert_never, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.counters import parse_counter
from pashe._internal.backends.keyspace_async import AsyncKeyspaceBackend
from pashe._internal.checks import validate_type
from pashe._internal.hooks import Hooks
from pashe._internal.keys.layout import KeyPrefix
from pashe._internal.keys.templates import Templates
from pashe._internal.limits.limiter_base import LIMIT, parse_cost
from pashe._internal.side_async import validate_async
from pashe._internal.units import MICROSECONDS_PER_SECOND
from pashe.errors import BackendError, OneProcessWarning, RateLimitedError
from pashe.hooks import ErrorEvent, Operation, RateLimitEvent
from pashe.limits import FixedWindow, Limit, RateLimitState, SlidingWindow, TokenBucket

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from types import TracebackType

    from pashe._internal.side_async import AsyncDecorator
    from pashe.hooks import Hook

_WINDOWS_KEPT: Final = 2
_ROUNDING: Final = 1e-9  # calls: the weighted count of a sliding window is a float
_PAST_THE_EDGE: Final = 4  # steps of the float of the clock: what now % per may be off by
_BUCKET_TRIES: Final = 10


class _AsyncCounter(Protocol):
    # The counters of one limit in the backend: how a call is counted, what is left, and how to forget every call.

    async def count(self, key: str, cost: int) -> RateLimitState:
        """Count a call of cost for key: RateLimitedError over the limit, which counts no refused call."""
        ...

    async def peek(self, key: str) -> RateLimitState: ...

    async def reset(self, key: str) -> None: ...


@final
class AsyncRateLimiter:
    """Counts calls per key in a backend, for every process over it, and refuses those over a limit.

    The counters live under prefix, apart from the entries of a cache over the same backend and
    prefix. Open it before the first call, as a
    cache; closing it leaves the backend open: it belongs to whoever made it.

    Examples:
        >>> from pashe import AsyncRateLimiter
        >>> from pashe.backends import AsyncMemoryBackend
        >>> from pashe.limits import SlidingWindow
        >>> async with AsyncRateLimiter(AsyncMemoryBackend(), prefix="app:") as limiter:
        ...     state = await limiter.count(SlidingWindow.per_minute(100), "ip:203.0.113.7")
        >>> state.remaining
        99
    """

    __slots__ = ("_backend", "_clock", "_hooks", "_templates")  # noqa: WPS226 - the slots of each counter

    def __init__(
        self,
        backend: AsyncBackend,
        /,
        *,
        prefix: str = "",
        hooks: list[Hook] | tuple[Hook, ...] = (),
        hmac_key: str | bytes | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Create the rate limiter of backend.

        Args:
            backend: where the counters live.
            prefix: put in front of every counter, as a cache puts its own in front of its keys.
            hooks: what the limiter tells about itself: each Hook gets every decision, and the
                errors of the backend it lets calls through.
            hmac_key: the secret of ``{name:hmac}`` in the key templates of limited.
            clock: wall-clock seconds, for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: hmac_key is shorter than 16 bytes.
        """
        validate_type("backend", backend, AsyncBackend)
        if not backend.shared_by_processes:
            msg = (
                "the counts live in this process alone, so each worker lets the whole limit through: "
                "use a shared backend, or silence OneProcessWarning if the service runs one process"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        self._backend = AsyncKeyspaceBackend(backend.without_copies, prefix, owner=type(self).__name__)
        self._hooks = Hooks(hooks)
        self._templates = Templates(hmac_key, owner=type(self).__name__)
        self._clock = clock

    async def count(
        self,
        limit: Limit,
        key: str,
        /,
        *,
        cost: int = 1,
        fail_open: bool = True,
    ) -> RateLimitState | None:
        """Count a call for key, and return what is left of the limit.

        Call it before the work it guards. A failing backend lets the call through uncounted,
        returns None and goes to on_error.

        Args:
            limit: the limit, such as ``SlidingWindow.per_minute(100)``.
            key: what the limit counts, such as ``f"ip:{ip}"``.
            cost: how many calls this one counts as, such as 5 for a heavy request.
            fail_open: let a call through when the backend fails; off, raise BackendError instead,
                for limits that guard against abuse.

        Returns:
            What is left of the limit after this call; None if the backend failed and the call
            went through uncounted.

        Raises:
            RateLimitedError: the key is over limit; retry_after says for how long.
            BackendError: the backend failed and fail_open is off.
            EntryTypeError: a counter of the limit holds what is not an integer, such as a value
                another program wrote under its key: fail_open lets through an outage, not that.
            InvalidOptionsError: cost is not from 1 to the calls of the limit.

        Examples:
            >>> from pashe import AsyncRateLimiter
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.limits import FixedWindow
            >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
            >>> state = await limiter.count(FixedWindow(calls=5, per=60), "login:ada@example.com", cost=2)
            >>> state.remaining
            3
        """
        validate_type("limit", limit, LIMIT)  # noqa: WPS226 - the name of the argument, as every method takes it
        validate_type("key", key, str)
        cost = parse_cost(limit, cost)

        try:
            state = await self._counter(limit).count(key, cost)
        except RateLimitedError:
            self._hooks.on_rate_limit(RateLimitEvent(key, allowed=False))
            raise
        except BackendError as error:
            if not fail_open:
                raise
            self._hooks.on_error(ErrorEvent(Operation.RATE_LIMIT, key, error))
            return None

        self._hooks.on_rate_limit(RateLimitEvent(key, allowed=True))
        return state

    async def peek(self, limit: Limit, key: str, /) -> RateLimitState:
        """Return what is left of the limit for key, counting nothing.

        For the RateLimit headers of a route that is not counted, or for a page of the limits of a user.

        Args:
            limit: the limit, as count takes it.
            key: what the limit counts, as count takes it.

        Returns:
            What is left of the limit now: remaining is 0 for a key over it, or banned.

        Raises:
            BackendError: the backend failed.
            EntryTypeError: a counter of the limit holds what is not an integer.

        Examples:
            >>> from pashe import AsyncRateLimiter
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.limits import FixedWindow
            >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
            >>> logins = FixedWindow(calls=5, per=60)
            >>> _ = await limiter.count(logins, "login:ada@example.com")
            >>> (await limiter.peek(logins, "login:ada@example.com")).remaining
            4
        """
        validate_type("limit", limit, LIMIT)
        validate_type("key", key, str)
        return await self._counter(limit).peek(key)

    async def reset(self, limit: Limit, key: str, /) -> None:
        """Forget every call counted for key, a ban of FixedWindow included: the next call has the whole limit.

        Args:
            limit: the limit, as count takes it.
            key: what the limit counts, as count takes it.

        Raises:
            BackendError: the backend failed: the calls stay counted.

        Examples:
            >>> from pashe import AsyncRateLimiter
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.limits import FixedWindow
            >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
            >>> logins = FixedWindow(calls=1, per=60, ban_for=3600)
            >>> _ = await limiter.count(logins, "login:ada@example.com")
            >>> await limiter.reset(logins, "login:ada@example.com")
            >>> (await limiter.count(logins, "login:ada@example.com")).remaining
            0
        """
        validate_type("limit", limit, LIMIT)
        validate_type("key", key, str)
        await self._counter(limit).reset(key)

    def limited(
        self,
        limit: Limit,
        /,
        *,
        key: str | None = None,
        cost: int = 1,
        fail_open: bool = True,
    ) -> AsyncDecorator:
        """Count every call of a function with count before it runs.

        Args:
            limit: the limit, such as ``SlidingWindow.per_minute(10)``.
            key: a str.format template over the arguments, such as ``"export:{user_id}"``; by
                default one limit for the function.
            cost: how many calls each one counts as, such as 5 for a heavy function.
            fail_open: let a call through when the backend fails; off, the call raises BackendError
                instead, for a function that guards against abuse.

        Returns:
            A decorator for a function of the side of the limiter; the function raises
            RateLimitedError over the limit.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: cost is not from 1 to the calls of the limit.

        Examples:
            >>> from pashe import AsyncRateLimiter
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.limits import SlidingWindow
            >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
            >>> @limiter.limited(SlidingWindow.per_minute(10), key="export:{user_id}")
            ... async def export(user_id: int) -> int:
            ...     return user_id
            >>> await export(1)
            1
        """
        validate_type("limit", limit, LIMIT)
        cost = parse_cost(limit, cost)

        key_template = self._templates.parse_key(key)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._templates.call_key(function, key_template)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                await self.count(limit, keys.format(args, kwargs)[0], cost=cost, fail_open=fail_open)
                return await function(*args, **kwargs)

            return wrapper

        return decorator

    async def open(self) -> None:
        """Connect the backend before the first call, which would otherwise, as a client of httpx does.

        Once closed, it raises ClosedError.
        """
        await self._backend.open()

    async def close(self) -> None:
        """Refuse every call from now on; the backend stays open, as it belongs to whoever made it."""
        await self._backend.close()

    async def __aenter__(self) -> Self:
        """Open the rate limiter, and close it when the block ends, an error included.

        Returns:
            The rate limiter itself.
        """
        await self.open()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the rate limiter."""
        await self.close()

    @override
    def __repr__(self) -> str:
        """Show the backend and the prefix of the limiter."""
        backend, prefix = self._backend.backend, self._backend.prefix
        return f"{type(self).__name__}({backend!r}, prefix={prefix!r})"

    def _counter(self, limit: Limit) -> _AsyncCounter:
        """The counters of limit, by its kind of window."""
        match limit:
            case SlidingWindow():
                return _AsyncSlidingCounter(self._backend, limit, hooks=self._hooks, clock=self._clock)
            case FixedWindow():
                return _AsyncFixedCounter(self._backend, limit, hooks=self._hooks)
            case TokenBucket():
                return _AsyncBucketCounter(self._backend, limit, clock=self._clock)
            case _:
                assert_never(limit)


@final
class _AsyncSlidingCounter:
    # A sliding window, from two counters of fixed windows: the current one counts in full, the previous one by how
    # much of it the sliding window still overlaps.
    __slots__ = ("_backend", "_clock", "_hooks", "_limit")

    def __init__(
        self,
        backend: AsyncBackend,
        limit: SlidingWindow,
        *,
        hooks: Hook,
        clock: Callable[[], float],
    ) -> None:
        self._backend = backend
        self._limit = limit
        self._hooks = hooks
        self._clock = clock

    async def count(self, key: str, cost: int) -> RateLimitState:
        limit, now = self._limit, self._clock()
        elapsed = now % limit.per
        current_key, previous_key = self._counters(key, now)

        current = await self._backend.incr(current_key, cost, ttl=_WINDOWS_KEPT * limit.per)
        previous = _count_of(await self._backend.get(previous_key))
        used = previous * (1 - elapsed / limit.per) + current

        # at the edge retry_after gave, rounding must not refuse
        if used > limit.calls + _ROUNDING:
            # refused calls are not counted; a counter evicted meanwhile comes back with its ttl, not forever
            try:
                await self._backend.incr(current_key, -cost, ttl=_WINDOWS_KEPT * limit.per)
            except BackendError as error:
                # refused all the same: the counter is too high until the window ends
                self._hooks.on_error(ErrorEvent(Operation.RATE_LIMIT_REFUSAL, key, error))
            raise RateLimitedError(self._retry_after(previous=previous, before=current - cost, now=now, cost=cost))

        return RateLimitState(limit.calls, max(0, math.floor(limit.calls - used)), limit.per - elapsed)

    async def peek(self, key: str) -> RateLimitState:
        limit, now = self._limit, self._clock()
        current, previous = await self._backend.get_many(list(self._counters(key, now)))

        elapsed = now % limit.per
        used = _count_of(previous) * (1 - elapsed / limit.per) + _count_of(current)
        return RateLimitState(limit.calls, max(0, math.floor(limit.calls - used)), limit.per - elapsed)

    async def reset(self, key: str) -> None:
        await self._backend.delete_many(list(self._counters(key, self._clock())))

    def _counters(self, key: str, now: float) -> tuple[str, str]:
        """The counters of the window now is in, and of the one before it."""
        limit = self._limit
        window = int(now // limit.per)
        previous = window - 1
        counters = f"{KeyPrefix.SLIDING_WINDOW}{limit.calls}/{_seconds_text(limit.per)}:{key}"
        return f"{counters}:w{window}", f"{counters}:w{previous}"

    def _retry_after(
        self,
        *,
        previous: int,
        before: int,
        now: float,
        cost: int,
    ) -> float:
        """How long until the weighted calls leave room for this one.

        The current window must end first if it alone is too full, else the previous one
        must slide out far enough. A few steps of the float of now more, so a call after
        the wait lands past the edge, not on it.
        """
        limit = self._limit
        room = limit.calls - cost
        elapsed = now % limit.per
        past_the_edge = _PAST_THE_EDGE * math.ulp(now)

        if before > room:
            return limit.per - elapsed + max(0, limit.per * (1 - room / before)) + past_the_edge

        share = (room - before) / previous
        return max(0, limit.per * (1 - share) - elapsed) + past_the_edge


@final
class _AsyncFixedCounter:
    # A fixed window, from its first call: one counter, and over the limit a ban as long as ban_for.
    __slots__ = ("_backend", "_hooks", "_limit")

    def __init__(self, backend: AsyncBackend, limit: FixedWindow, *, hooks: Hook) -> None:
        self._backend = backend
        self._limit = limit
        self._hooks = hooks

    async def count(self, key: str, cost: int) -> RateLimitState:
        limit, counter = self._limit, self._counter(key)
        used = await self._backend.incr(counter, cost, ttl=limit.per)

        if used - cost <= limit.calls < used:
            try:
                await self._backend.expire(counter, limit.ban_seconds)
            except BackendError as error:
                self._hooks.on_error(ErrorEvent(Operation.RATE_LIMIT_REFUSAL, key, error))
            raise RateLimitedError(limit.ban_seconds)

        reset_after = await self._backend.ttl(counter)
        if reset_after is not None and math.isinf(reset_after):
            reset_after = None

        if used > limit.calls:
            raise RateLimitedError(limit.ban_seconds if reset_after is None else reset_after)
        return RateLimitState(
            limit.calls, max(0, limit.calls - used), limit.per if reset_after is None else reset_after
        )

    async def peek(self, key: str) -> RateLimitState:
        limit, counter = self._limit, self._counter(key)
        used = _count_of(await self._backend.get(counter))
        reset_after = await self._backend.ttl(counter)
        if reset_after is None or math.isinf(reset_after):
            reset_after = limit.per
        return RateLimitState(limit.calls, max(0, limit.calls - used), reset_after)

    async def reset(self, key: str) -> None:
        await self._backend.delete(self._counter(key))

    def _counter(self, key: str) -> str:
        limit = self._limit
        return (
            f"{KeyPrefix.FIXED_WINDOW}{limit.calls}/{_seconds_text(limit.per)}/{_seconds_text(limit.ban_seconds)}:{key}"
        )


@final
class _AsyncBucketCounter:
    # A token bucket by GCRA: one moment a key, when the bucket is full again, in microseconds; a call moves it later
    # by its tokens, by compare-and-set, unless that is further than a full bucket holds.
    __slots__ = ("_backend", "_clock", "_limit")

    def __init__(self, backend: AsyncBackend, limit: TokenBucket, *, clock: Callable[[], float]) -> None:
        self._backend = backend
        self._limit = limit
        self._clock = clock

    async def count(self, key: str, cost: int) -> RateLimitState:
        limit, bucket = self._limit, self._bucket(key)
        for _ in range(_BUCKET_TRIES):
            stored = await self._backend.get(bucket)  # noqa: WPS476 - read again after another process changed it
            now = self._clock()
            full_at = max(now, _count_of(stored) / MICROSECONDS_PER_SECOND) + cost * limit.token_seconds
            # the tokens a full bucket holds, in seconds; past it the call waits for what it lacks
            over = full_at - now - limit.burst * limit.token_seconds
            if over > _ROUNDING:
                raise RateLimitedError(over)

            moment = b"%d" % math.ceil(full_at * MICROSECONDS_PER_SECOND)
            if stored is None:
                taken = await self._backend.add(bucket, moment, ttl=full_at - now)  # noqa: WPS476 - as above
            else:
                taken = await self._backend.set_if_equals(bucket, stored, moment, ttl=full_at - now)  # noqa: WPS476
            if taken:
                return self._state(full_at - now)

        msg = f"rate limit: the bucket of {key!r} changed under each of {_BUCKET_TRIES} tries"
        raise BackendError(msg)

    async def peek(self, key: str) -> RateLimitState:
        now = self._clock()
        full_at = _count_of(await self._backend.get(self._bucket(key))) / MICROSECONDS_PER_SECOND
        return self._state(max(0, full_at - now))

    async def reset(self, key: str) -> None:
        await self._backend.delete(self._bucket(key))

    def _state(self, until_full: float) -> RateLimitState:
        """What is left when the bucket is full again in until_full seconds."""
        limit = self._limit
        remaining = math.floor(limit.burst - until_full / limit.token_seconds + _ROUNDING)
        return RateLimitState(limit.burst, max(0, remaining), until_full)

    def _bucket(self, key: str) -> str:
        limit = self._limit
        return f"{KeyPrefix.TOKEN_BUCKET}{limit.calls}/{_seconds_text(limit.per)}/{limit.burst}:{key}"


def _count_of(counter: bytes | None) -> int:
    """A counter as incr stores it; 0 for none."""
    return 0 if counter is None else parse_counter("rate limit", counter)


def _seconds_text(seconds: float) -> str:
    """Seconds as a key names them, 60 and 60.0 alike: 60s, 0.5s; the repr of a float, so no two collide."""
    number = f"{float(seconds)!r}".removesuffix(".0")
    return f"{number}s"
