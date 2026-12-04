from __future__ import annotations

import enum
from typing import Final, Literal, TypedDict, final

SHARD_UNSUBSCRIBED: Final = "sunsubscribe"  # Redis moved the slot of a shard channel, and dropped its subscribers


@final
@enum.unique
class PubSubDelivery(enum.StrEnum):
    """How a pub/sub bus sends its messages over Redis."""

    CLASSIC = "classic"
    """PUBLISH: every node of a cluster gets every message. Redis and Valkey of any version."""
    SHARDED = "sharded"
    """SPUBLISH: only the nodes of the slot of the channel get them. Redis and Valkey 7 or later."""


class PubSubMessage(TypedDict):
    """What get_message of the pub/sub of redis-py gives: a message, or a reply to subscribing."""

    type: Literal[
        "subscribe",
        "unsubscribe",
        "psubscribe",
        "punsubscribe",
        "ssubscribe",
        "sunsubscribe",
        "message",
        "pmessage",
        "smessage",
        "pong",
    ]
    pattern: bytes | None
    channel: bytes | str
    data: bytes | int
