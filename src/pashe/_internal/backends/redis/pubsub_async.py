# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
"""The changes the Redis buses receive, as streams: written by hand for each side, as asyncio and threads differ."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import redis.asyncio.cluster  # noqa: WPS301 - it names redis, its asyncio package and its cluster too

from pashe._internal.backends.redis.clients import translated_errors
from pashe._internal.backends.redis.pubsub_base import SHARD_UNSUBSCRIBED
from pashe._internal.buses.messages import IDLE_SECONDS, decode_message
from pashe.errors import BackendError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from pashe._internal.backends.redis.clients import AsyncClient
    from pashe._internal.backends.redis.pubsub_base import PubSubMessage


async def aclassic_changes(client: AsyncClient, channel: str) -> AsyncGenerator[list[str] | None]:
    """The keys published on channel; None once subscribed and once redis-py reconnected.

    BackendError: the connection is lost.
    """
    with translated_errors():
        if isinstance(client, redis.asyncio.RedisCluster):
            # the same client back: a cluster not used yet knows no slots, so subscribe would fail
            client = await client.initialize()
        async with client.pubsub() as pubsub:
            # Redis counts the subscriber once it replies: the reply is the first None, and one of every reconnect
            await pubsub.subscribe(channel)
            while True:  # noqa: WPS457 - not listen: before redis-py 8.1 its reads fail after socket_timeout of quiet
                received = cast("PubSubMessage | None", await pubsub.get_message(timeout=IDLE_SECONDS))
                if received is not None:
                    yield decode_message(received["data"])


async def asharded_changes(client: AsyncClient, channel: str) -> AsyncGenerator[list[str] | None]:
    """The keys published on the shard channel; None once subscribed and once redis-py reconnected.

    BackendError: the connection is lost, or the slot of the channel moved.
    """
    with translated_errors():
        if isinstance(client, redis.asyncio.RedisCluster):
            client = await client.initialize()
        # with the messages of subscribing: the sunsubscribe of a moved slot is one of them
        async with client.pubsub() as pubsub:
            await pubsub.ssubscribe(channel)

            cluster = isinstance(pubsub, redis.asyncio.cluster.ClusterPubSub)
            read = pubsub.get_sharded_message if cluster else pubsub.get_message
            while True:  # noqa: WPS457 - as in classic_changes
                received = cast("PubSubMessage | None", await read(timeout=IDLE_SECONDS))
                if received is None:
                    continue
                if received["type"] == SHARD_UNSUBSCRIBED:
                    # messages of the move are lost
                    msg = f"redis: the slot of {channel} moved"
                    raise BackendError(msg)
                yield decode_message(received["data"])
