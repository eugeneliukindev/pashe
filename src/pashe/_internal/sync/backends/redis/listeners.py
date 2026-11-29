# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
"""The changes the Redis buses hear, as streams: written by hand for each side, as asyncio and threads differ.

Each yields an empty list at least every POLL_SECONDS seconds, as the contract of InvalidationBus asks.
"""

from __future__ import annotations

import contextlib
import functools
import time
from typing import TYPE_CHECKING, cast

from redis import RedisError
from redis.cluster import ClusterPubSub

from pashe._internal.backoff import Retries
from pashe._internal.redis.clients import is_outage
from pashe._internal.redis.messages import decode_message
from pashe._internal.redis.pubsub import POLL_SECONDS, SHARD_MESSAGE, SHARD_UNSUBSCRIBED

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from pashe._internal.backoff import Backoff
    from pashe._internal.redis.clients import Client
    from pashe._internal.redis.messages import PubSubMessage


def classic_changes(client: Client, channel: str, reconnect: Backoff) -> Generator[list[str] | None]:
    """The keys published on channel; None once subscribed and after every lost connection."""
    return _reconnecting(functools.partial(_classic_session, client, channel), reconnect)


def sharded_changes(client: Client, channel: str, reconnect: Backoff) -> Generator[list[str] | None]:
    """The keys published on the shard channel; None once subscribed, after a lost connection and a moved slot."""
    return _reconnecting(functools.partial(_sharded_session, client, channel), reconnect)


def _reconnecting(  # noqa: WPS325 - None drops every copy: a message of its own, not a bare yield
    session: Callable[[], Generator[list[str] | None]],
    reconnect: Backoff,
) -> Generator[list[str] | None]:
    """The changes of one session after another: one that ends opens the next, a lost connection after a pause."""
    retries = Retries(reconnect)
    while True:
        try:
            with contextlib.closing(session()) as changes:  # closed with this stream: its connection too
                yield from changes
        except RedisError as error:
            if not is_outage(error):
                raise  # not a lost connection: the follower reports it
            yield None  # messages may have been lost meanwhile
            yield from _wait(retries.next_delay())


def _classic_session(client: Client, channel: str) -> Generator[list[str] | None]:
    with client.pubsub(ignore_subscribe_messages=True) as pubsub:  # type: ignore[no-untyped-call]  # redis-py leaves it untyped
        pubsub.subscribe(channel)
        yield None  # a copy made before the subscription may be old
        while True:  # noqa: WPS457 - a stream of changes never ends; closing it ends the session
            received = cast("PubSubMessage | None", pubsub.get_message(timeout=POLL_SECONDS))
            yield [] if received is None else decode_message(received["data"])  # its own too: a copy goes


def _sharded_session(client: Client, channel: str) -> Generator[list[str] | None]:
    # with the messages of subscribing: the sunsubscribe of a moved slot is one of them
    with client.pubsub() as pubsub:  # type: ignore[no-untyped-call]  # redis-py leaves it untyped
        pubsub.ssubscribe(channel)
        read = pubsub.get_sharded_message if isinstance(pubsub, ClusterPubSub) else pubsub.get_message
        yield None  # a copy made before the subscription may be old
        while True:  # noqa: WPS457 - as in _classic_session; a moved slot ends the session
            received = cast("PubSubMessage | None", read(timeout=POLL_SECONDS))
            if received is None:
                yield []  # quiet: the reader may stop
            elif received["type"] == SHARD_UNSUBSCRIBED:
                return  # the next session subscribes again, and every copy goes: messages of the move are lost
            elif received["type"] == SHARD_MESSAGE:
                yield decode_message(received["data"])


def _wait(seconds: float) -> Generator[list[str]]:
    """Wait seconds before a reconnect, an empty list every POLL_SECONDS of it, so the reader may stop meanwhile."""
    deadline = time.monotonic() + seconds
    left = seconds
    while left > 0:
        time.sleep(min(POLL_SECONDS, left))
        yield []
        left = deadline - time.monotonic()
