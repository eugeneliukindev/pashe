# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
from __future__ import annotations

import asyncio
import contextlib
import inspect
from typing import TYPE_CHECKING, Final

import redis.asyncio  # noqa: WPS301 - it names redis and its asyncio package too
import redis.exceptions  # noqa: WPS301
from redis.connection import AbstractConnection

from pashe.errors import BackendError, EntryTypeError, InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Generator

type Client = redis.Redis | redis.RedisCluster
type AsyncClient = redis.asyncio.Redis | redis.asyncio.RedisCluster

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


def validate_client(client: Client | AsyncClient) -> None:
    settings = client.get_connection_kwargs()

    if settings.get("decode_responses"):
        msg = "redis: a backend needs a client without decode_responses: it stores bytes"
        raise InvalidOptionsError(msg)

    # a Redis that hangs would hang every call, past the breaker
    if settings.get("socket_timeout", _default_timeout()) is None:
        msg = "redis: a backend needs a client with socket_timeout, such as Redis.from_url(url, socket_timeout=1)"
        raise InvalidOptionsError(msg)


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


def disconnect_cluster_pools(client: Client) -> None:
    """Close the sockets of every node of a sync cluster; any other client closes its own.

    RedisCluster.from_url builds the client of each node over a pool its close does not close, so
    the sockets would stay open until the garbage collector finds them.
    """
    if isinstance(client, redis.RedisCluster):
        client.disconnect_connection_pools()  # type: ignore[no-untyped-call]  # redis-py leaves it untyped


async def adisconnect_cluster_pools(client: AsyncClient) -> None:
    """Close the sockets of every node of an async cluster; any other client closes its own.

    The twin unasyncd turns into disconnect_cluster_pools, which the sync side needs: without this
    call there, the generated sync backend would leave the sockets of a cluster open.
    """
    if isinstance(client, redis.asyncio.RedisCluster):
        await asyncio.gather(*(node.disconnect() for node in client.get_nodes()))


def _default_timeout() -> float | None:
    """What a connection of a client not given socket_timeout takes, as from_url: 5 seconds from redis-py 8, none before.

    None when redis-py names no such parameter any more: the client must then give one.
    """
    parameter = inspect.signature(AbstractConnection.__init__).parameters.get("socket_timeout")
    return None if parameter is None else parameter.default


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
