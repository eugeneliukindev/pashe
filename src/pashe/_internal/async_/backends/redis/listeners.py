# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
"""The changes the Redis buses hear, as streams: written by hand for each side, as asyncio and threads differ."""

from __future__ import annotations

import asyncio
import contextlib
import functools
from typing import TYPE_CHECKING, cast

import redis.asyncio.cluster  # noqa: WPS301 - it names redis, its asyncio package and its cluster too

from pashe._internal.backoff import Retries
from pashe._internal.redis.clients import is_outage
from pashe._internal.redis.messages import decode_message
from pashe._internal.redis.pubsub import POLL_SECONDS, SHARD_MESSAGE, SHARD_UNSUBSCRIBED

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from pashe._internal.backoff import Backoff
    from pashe._internal.redis.clients import AsyncClient
    from pashe._internal.redis.messages import PubSubMessage


def aclassic_changes(client: AsyncClient, channel: str, reconnect: Backoff) -> AsyncGenerator[list[str] | None]:
    """The keys published on channel; None once subscribed and after every lost connection."""
    return _reconnecting(functools.partial(_classic_session, client, channel), reconnect)


def asharded_changes(client: AsyncClient, channel: str, reconnect: Backoff) -> AsyncGenerator[list[str] | None]:
    """The keys published on the shard channel; None once subscribed, after a lost connection and a moved slot."""
    return _reconnecting(functools.partial(_sharded_session, client, channel), reconnect)


async def _reconnecting(
    session: Callable[[], AsyncGenerator[list[str] | None]],
    reconnect: Backoff,
) -> AsyncGenerator[list[str] | None]:
    """The changes of one session after another: one that ends opens the next, a lost connection after a pause."""
    retries = Retries(reconnect)
    while True:
        try:
            async with contextlib.aclosing(session()) as changes:  # closed with this stream: its connection too
                async for keys in changes:
                    yield keys
        except redis.asyncio.RedisError as error:
            if not is_outage(error):
                raise  # not a lost connection: the follower reports it
            yield None  # messages may have been lost meanwhile
            await asyncio.sleep(retries.next_delay())


async def _classic_session(client: AsyncClient, channel: str) -> AsyncGenerator[list[str] | None]:
    if isinstance(client, redis.asyncio.RedisCluster):
        # the same client back: a cluster not used yet knows no slots, so subscribe would fail
        client = await client.initialize()
    async with client.pubsub(ignore_subscribe_messages=True) as pubsub:
        await pubsub.subscribe(channel)
        yield None  # a copy made before the subscription may be old
        while True:  # noqa: WPS457 - not listen: before redis-py 8.1 its reads fail after socket_timeout of quiet
            received = cast("PubSubMessage | None", await pubsub.get_message(timeout=POLL_SECONDS))
            if received is not None:
                yield decode_message(received["data"])  # its own too: a copy goes, read again


async def _sharded_session(client: AsyncClient, channel: str) -> AsyncGenerator[list[str] | None]:
    if isinstance(client, redis.asyncio.RedisCluster):
        client = await client.initialize()  # as in _classic_session
    # with the messages of subscribing: the sunsubscribe of a moved slot is one of them
    async with client.pubsub() as pubsub:
        await pubsub.ssubscribe(channel)
        cluster = isinstance(pubsub, redis.asyncio.cluster.ClusterPubSub)
        read = pubsub.get_sharded_message if cluster else pubsub.get_message
        yield None  # a copy made before the subscription may be old
        while True:  # noqa: WPS457 - as in _classic_session; a moved slot ends the session
            received = cast("PubSubMessage | None", await read(timeout=POLL_SECONDS))
            if received is None:
                continue
            if received["type"] == SHARD_UNSUBSCRIBED:
                return  # the next session subscribes again, and every copy goes: messages of the move are lost
            if received["type"] == SHARD_MESSAGE:
                yield decode_message(received["data"])
