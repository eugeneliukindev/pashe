from __future__ import annotations

import enum
from typing import Final, final

POLL_SECONDS: Final = 1.0
SHARD_MESSAGE: Final = "smessage"
SHARD_UNSUBSCRIBED: Final = "sunsubscribe"  # Redis moved the slot of a shard channel, and dropped its subscribers


@final
@enum.unique
class PubSubDelivery(enum.StrEnum):
    """How a pub/sub bus sends its messages over Redis."""

    CLASSIC = "classic"
    """PUBLISH: every node of a cluster gets every message. Redis and Valkey of any version."""
    SHARDED = "sharded"
    """SPUBLISH: only the nodes of the slot of the channel get them. Redis and Valkey 7 or later."""
