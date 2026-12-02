from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, Final, final, override

from pashe._internal.async_.backends.backend import AsyncBackend
from pashe._internal.async_.backends.memcached.connections import AsyncMemcachedConnections
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.checks import FUNCTION, parse_int, parse_positive_seconds, validate_type
from pashe._internal.counters import parse_counter, validate_int64
from pashe._internal.memcached import protocol
from pashe.errors import BackendError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe.options import Duration

_MAX_PORT: Final = 65535

# A key that changes under every turn of a CAS loop: a server that keeps answering EX, as memcached
# before 1.6.13 does to a delete under a CAS token, fails the call instead of holding it forever
_TURNS: Final = 100


@final
class AsyncMemcachedBackend(AsyncBackend):
    """A backend over one memcached of version 1.6.13 or later, through its meta commands.

    It needs no extra: pashe speaks the protocol itself. Every process over the same memcached sees
    the same entries, tags, locks and rate limits. An entry lives at least its TTL, and up to two
    seconds longer: memcached stores whole seconds, and its clock ticks once a second. memcached
    drops entries when its memory runs out, the least recently used first, and that includes a
    lock or the count of a rate limit: give it room enough for them.

    Examples:
        A cache over memcached; the backend connects at its first call:

        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemcachedBackend
        >>> from pashe.breakers import CircuitBreaker
        >>> cache = AsyncCache(
        ...     AsyncMemcachedBackend("memcached.internal", port=11211, timeout=0.5, breaker=CircuitBreaker())
        ... )
    """

    __slots__ = ("_breaker", "_clock", "_connections")

    def __init__(
        self,
        host: str = "localhost",
        /,
        *,
        port: int = 11211,
        timeout: Duration = 1,
        breaker: Breaker | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Create a backend over the memcached at host and port; it connects at the first call.

        Args:
            host: the name or the address of the server.
            port: its port.
            timeout: how long to wait for memcached to connect and to response a call, in seconds
                or as a timedelta, before the call raises BackendError.
            breaker: decides whether a call may reach memcached, such as a CircuitBreaker that skips
                it for a while after it failed several times in a row; NoOpBreaker, which skips
                none, by default.
            clock: seconds of the Unix time, which a TTL past 30 days is sent as; for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: port is not a port, or timeout is not more than 0.
        """
        validate_type("host", host, str)
        parse_int("port", port, low=1, high=_MAX_PORT, meaning="the port of memcached, 1 to 65535")
        seconds = parse_positive_seconds("timeout", timeout, "how long a call waits for memcached")
        validate_type("breaker", breaker, Breaker | None)
        validate_type("clock", clock, FUNCTION)

        self._connections = AsyncMemcachedConnections(host, port, seconds)
        self._breaker = NoOpBreaker() if breaker is None else breaker
        self._clock = clock

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        if not keys:
            return []
        responses = await self._responses([protocol.get(key, b"v") for key in keys])
        return [response.value for response in responses]

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if not values:
            return
        flags = protocol.ttl_flag(ttl, self._clock())
        await self._responses([protocol.store(key, value, flags) for key, value in values.items()])

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        for _ in range(_TURNS):
            flags = protocol.ttl_flag(ttl, self._clock())
            if (await self._response(protocol.store(key, value, b"%b ME" % flags))).code == protocol.DONE:
                return True
            current = await self._response(protocol.get(key, b"v c"))
            if current.code == protocol.MISS:
                continue
            if current.value != value:
                return False
            # the key holds this very value: a repeat of a call whose response was lost takes it again
            taken = await self._response(protocol.store(key, value, b"%b C%d" % (flags, current.cas)))
            if taken.code == protocol.DONE:
                return True
        raise _kept_changing(key)

    @override
    async def delete(self, key: str, /) -> bool:
        return (await self._response(protocol.delete(key))).code == protocol.DONE

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return await self._if_equals(key, value, lambda cas: protocol.delete(key, b"C%d" % cas))

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        # memcached has no touch under a CAS token: the same value again, with the new TTL
        return await self._if_equals(
            key, value, lambda cas: protocol.store(key, value, b"%b C%d" % (protocol.ttl_flag(ttl, self._clock()), cas))
        )

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        if not keys:
            return 0
        responses = await self._responses([protocol.delete(key) for key in dict.fromkeys(keys)])
        return sum(response.code == protocol.DONE for response in responses)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        validate_int64("memcached.by", by)
        # the counters of memcached hold no sign and stop at 0: pashe counts itself, under a CAS token
        for _ in range(_TURNS):
            current = await self._response(protocol.get(key, b"v c t"))
            if current.code == protocol.MISS:
                new = by
                flags = b"%b ME" % protocol.ttl_flag(ttl, self._clock())
            else:
                new = parse_counter("memcached", current.value or b"") + by
                validate_int64("memcached.result", new)
                # the TTL the counter has goes with the new value
                left = current.seconds_left
                ttl_left = protocol.ttl_flag(None if math.isinf(left) else left, self._clock())
                flags = b"%b C%d" % (ttl_left, current.cas)
            if (await self._response(protocol.store(key, str(new).encode(), flags))).code == protocol.DONE:
                return new
        raise _kept_changing(key)

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return (await self._response(protocol.get(key, protocol.ttl_flag(ttl, self._clock())))).code == protocol.DONE

    @override
    async def ttl(self, key: str, /) -> float | None:
        response = await self._response(protocol.get(key, b"t"))
        return None if response.code == protocol.MISS else response.seconds_left

    @override
    async def ping(self) -> None:
        await self._response(protocol.NO_OP)

    @override
    async def aclose(self) -> None:
        await self._connections.aclose()

    async def _responses(self, commands: Sequence[bytes]) -> list[protocol.Response]:
        """Send commands at once through the breaker; a response pashe doesn't know is a RuntimeError."""
        with self._breaker.guarding():
            responses = await self._connections.send(commands)
        for response in responses:
            if response.code not in protocol.KNOWN:
                msg = f"memcached answered {response.code!r}, which pashe doesn't know"
                raise RuntimeError(msg)
        return responses

    async def _response(self, command: bytes) -> protocol.Response:
        """Send one command; as _responses."""
        return (await self._responses([command]))[0]

    async def _if_equals(
        self,
        key: str,
        value: bytes,
        command: Callable[[int], bytes],
    ) -> bool:
        """Send command of the CAS token of key while key holds value; whether memcached took it."""
        for _ in range(_TURNS):
            current = await self._response(protocol.get(key, b"v c"))
            if current.code == protocol.MISS or current.value != value:
                return False
            done = await self._response(command(current.cas))
            if done.code != protocol.EXISTS:
                return done.code == protocol.DONE
        raise _kept_changing(key)


def _kept_changing(key: str) -> BackendError:
    msg = f"memcached: {key!r} changed under each of {_TURNS} tries"
    return BackendError(msg)
