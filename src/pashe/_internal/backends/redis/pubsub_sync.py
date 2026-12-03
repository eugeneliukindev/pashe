# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
"""The changes the Redis buses receive, as streams: written by hand for each side, as asyncio and threads differ.

Each yields an empty list at least every IDLE_SECONDS seconds, as the contract of InvalidationBus asks.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from redis.cluster import ClusterPubSub

from pashe._internal.backends.redis.clients import translated_errors
from pashe._internal.backends.redis.pubsub_base import SHARD_UNSUBSCRIBED
from pashe._internal.buses.messages import IDLE_SECONDS, decode_message
from pashe.errors import BackendError

if TYPE_CHECKING:
    from collections.abc import Generator

    from pashe._internal.backends.redis.clients import Client
    from pashe._internal.backends.redis.pubsub_base import PubSubMessage


def classic_changes(client: Client, channel: str) -> Generator[list[str] | None]:
    """The keys published on channel; None once subscribed and once redis-py reconnected.

    BackendError: the connection is lost.
    """
    with translated_errors(), client.pubsub() as pubsub:  # type: ignore[no-untyped-call]  # redis-py leaves it untyped
        # Redis counts the subscriber once it replies: the reply is the first None, and one of every reconnect
        pubsub.subscribe(channel)
        while True:  # noqa: WPS457 - a stream of changes never ends; closing it ends the session
            received = cast("PubSubMessage | None", pubsub.get_message(timeout=IDLE_SECONDS))
            yield [] if received is None else decode_message(received["data"])


def sharded_changes(client: Client, channel: str) -> Generator[list[str] | None]:
    """The keys published on the shard channel; None once subscribed and once redis-py reconnected.

    BackendError: the connection is lost, or the slot of the channel moved.
    """
    # with the messages of subscribing: the sunsubscribe of a moved slot is one of them
    with translated_errors(), client.pubsub() as pubsub:  # type: ignore[no-untyped-call]  # redis-py leaves it untyped
        pubsub.ssubscribe(channel)

        read = pubsub.get_sharded_message if isinstance(pubsub, ClusterPubSub) else pubsub.get_message
        while True:  # noqa: WPS457 - as in classic_changes
            received = cast("PubSubMessage | None", read(timeout=IDLE_SECONDS))
            if received is None:
                yield []
            elif received["type"] == SHARD_UNSUBSCRIBED:
                # messages of the move are lost
                msg = f"redis: the slot of {channel} moved"
                raise BackendError(msg)
            else:
                yield decode_message(received["data"])
