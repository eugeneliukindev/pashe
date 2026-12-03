from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, Final, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.counters import parse_counter, validate_int64
from pashe._internal.backends.memcached import protocol
from pashe._internal.backends.memcached.connections_async import AsyncMemcachedConnections
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.checks import parse_int, parse_positive_seconds
from pashe.errors import BackendError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe.options import Duration

_MAX_PORT: Final = 65535
_IF_CAS: Final = b"%b C%d"  # the flags, then the CAS token the entry must hold

# A key that changes under every turn of a CAS loop: a server that keeps answering EX, as memcached
# before 1.6.13 does to a delete under a CAS token, fails the call instead of holding it forever
_TURNS: Final = 100
_DELETE_PAGE: Final = 1000  # keys per send of delete_all: a few dozen KB a round trip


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

    __slots__ = ("_breaker", "_connections")

    def __init__(
        self,
        host: str = "localhost",
        /,
        *,
        port: int = 11211,
        timeout: Duration = 1,
        breaker: Breaker | None = None,
    ) -> None:
        """Create a backend over the memcached at host and port; it connects at the first call.

        Args:
            host: the name or the address of the server.
            port: its port.
            timeout: how long to wait for memcached to connect and to answer a call, in seconds
                or as a timedelta, before the call raises BackendError.
            breaker: decides whether a call may reach memcached, such as a CircuitBreaker that skips
                it for a while after it failed several times in a row; NoOpBreaker, which skips
                none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: port is not a port, or timeout is not more than 0.
        """
        parse_int("port", port, low=1, high=_MAX_PORT, meaning="the port of memcached, 1 to 65535")
        seconds = parse_positive_seconds("timeout", timeout, "how long a call waits for memcached")

        self._connections = AsyncMemcachedConnections(host, port, seconds)
        self._breaker = NoOpBreaker() if breaker is None else breaker

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        if not keys:
            return []
        responses = await self._send_commands([protocol.get(key, b"v") for key in keys])
        return [response.value for response in responses]

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if not values:
            return
        flags = protocol.ttl_flag(ttl, time.time())
        await self._send_commands([protocol.store(key, value, flags) for key, value in values.items()])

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
            flags = protocol.ttl_flag(ttl, time.time())
            if (await self._response(protocol.store(key, value, b"%b ME" % flags))).code == protocol.Code.DONE:
                return True

            current = await self._response(protocol.get(key, b"v c"))
            if current.code == protocol.Code.MISS:
                continue
            if current.value != value:
                return False

            # the key holds this very value: a repeat of a call whose response was lost takes it again
            taken = await self._response(protocol.store(key, value, _IF_CAS % (flags, current.cas)))
            if taken.code == protocol.Code.DONE:
                return True
        raise _contention_error(key)

    @override
    async def delete(self, key: str, /) -> bool:
        return (await self._response(protocol.delete(key))).code == protocol.Code.DONE

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        if not keys:
            return 0
        responses = await self._send_commands([protocol.delete(key) for key in dict.fromkeys(keys)])
        return sum(response.code == protocol.Code.DONE for response in responses)

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        """As the contract says, over a dump of every key the server holds, which it walks whole.

        memcached lists no keys by their start, so this reads every key of the server, those of other
        applications too, and deletes the ones that match: a call as long as the server is big.
        """
        deleted = 0
        page: list[bytes] = []
        with self._breaker.guarding():
            async for stored in self._connections.dump_keys():
                if protocol.starts_with(stored, start) and not (but and protocol.starts_with(stored, but)):
                    page.append(stored)
                if len(page) == _DELETE_PAGE:
                    deleted += await self._delete_stored(page)  # noqa: WPS476 - a page a round trip
                    page.clear()
            if page:
                deleted += await self._delete_stored(page)
        return deleted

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
            if current.code == protocol.Code.MISS:
                new = by
                flags = b"%b ME" % protocol.ttl_flag(ttl, time.time())
            else:
                new = parse_counter("memcached", current.value or b"") + by
                validate_int64("memcached.result", new)
                # the TTL the counter has goes with the new value
                left = current.seconds_left
                ttl_left = protocol.ttl_flag(None if math.isinf(left) else left, time.time())
                flags = _IF_CAS % (ttl_left, current.cas)

            if (await self._response(protocol.store(key, str(new).encode(), flags))).code == protocol.Code.DONE:
                return new
        raise _contention_error(key)

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return (await self._response(protocol.get(key, protocol.ttl_flag(ttl, time.time())))).code == protocol.Code.DONE

    @override
    async def ttl(self, key: str, /) -> float | None:
        response = await self._response(protocol.get(key, b"t"))
        return None if response.code == protocol.Code.MISS else response.seconds_left

    @override
    async def set_if_equals(
        self,
        key: str,
        value: bytes,
        new_value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return await self._if_equals(
            key,
            value,
            lambda cas: protocol.store(key, new_value, _IF_CAS % (protocol.ttl_flag(ttl, time.time()), cas)),
        )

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
            key, value, lambda cas: protocol.store(key, value, _IF_CAS % (protocol.ttl_flag(ttl, time.time()), cas))
        )

    @override
    async def ping(self) -> None:
        await self._response(protocol.NO_OP)

    @override
    async def open(self) -> None:
        """Do nothing: a connection opens with the command that needs it."""

    @override
    async def close(self) -> None:
        await self._connections.close()

    async def _delete_stored(self, page: Sequence[bytes]) -> int:
        """Delete the keys of page, as the server stores them, in one send; how many it held."""
        responses = await self._connections.send([protocol.delete_stored(stored) for stored in page])
        return sum(response.code == protocol.Code.DONE for response in responses)

    async def _send_commands(self, commands: Sequence[bytes]) -> list[protocol.Response]:
        """Send commands at once through the breaker."""
        with self._breaker.guarding():
            return await self._connections.send(commands)

    async def _response(self, command: bytes) -> protocol.Response:
        """Send one command; as _send_commands."""
        return (await self._send_commands([command]))[0]

    async def _if_equals(
        self,
        key: str,
        value: bytes,
        command: Callable[[int], bytes],
    ) -> bool:
        """Send command of the CAS token of key while key holds value; whether memcached took it."""
        for _ in range(_TURNS):
            current = await self._response(protocol.get(key, b"v c"))
            if current.code == protocol.Code.MISS or current.value != value:
                return False

            done = await self._response(command(current.cas))
            if done.code != protocol.Code.EXISTS:
                return done.code == protocol.Code.DONE
        raise _contention_error(key)


def _contention_error(key: str) -> BackendError:
    msg = f"memcached: {key!r} changed under each of {_TURNS} tries"
    return BackendError(msg)
