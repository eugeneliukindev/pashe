from __future__ import annotations

from typing import TypedDict


class PubSubMessage(TypedDict):
    """What get_message of the pub/sub of redis-py gives: a message, or a reply to subscribing."""

    type: str
    pattern: bytes | None
    channel: bytes | str
    data: bytes | int
