# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
from __future__ import annotations

import asyncio
import contextlib
import inspect
import math
from typing import TYPE_CHECKING, Final

import redis.asyncio  # noqa: WPS301 - it names redis and its asyncio package too
import redis.exceptions  # noqa: WPS301
from redis.connection import AbstractConnection

from pashe.errors import BackendError, EntryTypeError, InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Generator

# Compare-and-delete and compare-and-expire: only the owner of a lock releases or extends it.
DELETE_IF_EQUALS: Final = """
if redis.call("GET", KEYS[1]) == ARGV[1] then return redis.call("DEL", KEYS[1]) end
return 0
"""
EXPIRE_IF_EQUALS: Final = """
if redis.call("GET", KEYS[1]) == ARGV[1] then return redis.call("PEXPIRE", KEYS[1], ARGV[2]) end
return 0
"""

# SET NX, but a key that holds this very value takes it again: a client retries a SET whose answer
# a dropped connection lost, and NX alone would answer that the key is taken, by the caller itself.
ADD: Final = """
local current = redis.call("GET", KEYS[1])
if current and current ~= ARGV[1] then return 0 end
if ARGV[2] == "" then redis.call("SET", KEYS[1], ARGV[1]) else redis.call("SET", KEYS[1], ARGV[1], "PX", ARGV[2]) end
return 1
"""

# Count in a key made with a TTL when it is missing: one key, so on a cluster one node runs it whole.
INCR_WITH_TTL: Final = """
redis.call("SET", KEYS[1], "0", "PX", ARGV[2], "NX")
return redis.call("INCRBY", KEYS[1], ARGV[1])
"""

_MILLISECONDS_PER_SECOND: Final = 1000
_NO_KEY: Final = -2  # what PTTL answers for a missing key
_NO_EXPIRY: Final = -1  # what PTTL answers for a key without a TTL
# ConnectionError covers a lost connection, a full pool and a Redis that loads its data, TryAgainError and
# ClusterDownError a cluster that moves slots, ReadOnlyError a replica a failover left behind
_OUTAGES: Final = (
    redis.exceptions.ConnectionError,
    redis.exceptions.TimeoutError,
    redis.exceptions.ClusterDownError,
    redis.exceptions.TryAgainError,
    redis.exceptions.ReadOnlyError,
    redis.exceptions.OutOfMemoryError,
)
# ConnectionErrors that no wait fixes
_REFUSED_LOGINS: Final = (redis.exceptions.AuthenticationError, redis.exceptions.AuthorizationError)

type Client = redis.Redis | redis.RedisCluster
type AsyncClient = redis.asyncio.Redis | redis.asyncio.RedisCluster


def validate_client(client: Client | AsyncClient) -> None:
    settings = client.get_connection_kwargs()

    if settings.get("decode_responses"):
        msg = "redis: a backend needs a client without decode_responses: it stores bytes"
        raise InvalidOptionsError(msg)

    # a Redis that hangs would hang every call, past the breaker
    if settings.get("socket_timeout", _default_timeout()) is None:
        msg = "redis: a backend needs a client with socket_timeout, such as Redis.from_url(url, socket_timeout=1)"
        raise InvalidOptionsError(msg)


def _default_timeout() -> object:
    """What a connection of a client not given socket_timeout takes, as from_url: 5 seconds from redis-py 8, none before.

    None when redis-py names no such parameter any more: the client must then give one.
    """
    parameter = inspect.signature(AbstractConnection.__init__).parameters.get("socket_timeout")
    return None if parameter is None else parameter.default


@contextlib.contextmanager
def translated_errors() -> Generator[None]:
    """The errors of redis-py raised as those of pashe; an async call awaits in it as a sync one does.

    An outage becomes BackendError, and an answer a caller tells apart becomes its own error; the rest,
    such as a bad argument or a script that fails, shows a bug of pashe and goes up as it is.
    """
    try:
        yield
    except redis.exceptions.RedisError as error:
        translated = _translated(error)
        if translated is None:
            raise
        raise translated from error


def is_outage(error: redis.exceptions.RedisError) -> bool:
    """Whether Redis is down, busy or failing over: the same call may work later, unlike a refused login."""
    return isinstance(error, _OUTAGES) and not isinstance(error, _REFUSED_LOGINS)


def px(ttl: float | None) -> int | None:
    return None if ttl is None else milliseconds(ttl)


def milliseconds(ttl: float) -> int:
    return max(1, math.ceil(ttl * _MILLISECONDS_PER_SECOND))


def seconds_left(pttl: int) -> float | None:
    if pttl == _NO_KEY:
        return None
    if pttl == _NO_EXPIRY:
        return math.inf
    return pttl / _MILLISECONDS_PER_SECOND


def disconnect_cluster_pools(
    client: Client | AsyncClient,
) -> None:
    """Close the sockets of every node of a sync cluster; any other client closes its own.

    RedisCluster.from_url builds the client of each node over a pool its close does not close, so
    the sockets would stay open until the garbage collector finds them.
    """
    if isinstance(client, redis.RedisCluster):
        client.disconnect_connection_pools()  # type: ignore[no-untyped-call]  # redis-py leaves it untyped


async def adisconnect_cluster_pools(
    client: Client | AsyncClient,
) -> None:
    """Close the sockets of every node of an async cluster; any other client closes its own.

    The twin unasyncd turns into disconnect_cluster_pools, which the sync side needs: without this
    call there, the generated sync backend would leave the sockets of a cluster open.
    """
    if isinstance(client, redis.asyncio.RedisCluster):
        await asyncio.gather(*(node.disconnect() for node in client.get_nodes()))


def _translated(error: redis.exceptions.RedisError) -> OverflowError | EntryTypeError | BackendError | None:
    """None: a bug of pashe, raised as it is."""
    msg = f"redis: {error}"
    if isinstance(error, redis.exceptions.ResponseError) and "overflow" in msg:
        return OverflowError(msg)
    if isinstance(error, redis.exceptions.ResponseError) and ("not an integer" in msg or "WRONGTYPE" in msg):
        return EntryTypeError(msg)
    if is_outage(error):
        return BackendError(msg)
    return None
