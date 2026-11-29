from __future__ import annotations

import json
from typing import TYPE_CHECKING, Final, TypedDict

if TYPE_CHECKING:
    from collections.abc import Sequence

_KEYS: Final = "keys"


class PubSubMessage(TypedDict):
    """What get_message of the pub/sub of redis-py gives: a message, or a reply to subscribing."""

    type: str  # such as "message", "smessage" or "sunsubscribe"
    pattern: bytes | None
    channel: bytes | str
    data: bytes | int  # what was published; the count of subscriptions in a reply to subscribing


def encode_message(keys: Sequence[str] | None) -> str:
    return json.dumps({_KEYS: keys and list(keys)})


def decode_message(data: object) -> list[str] | None:
    """The keys of a message.

    None for every key, and for a message pashe cannot read, which drops every copy. A
    message of an older pashe also names its sender: it is not read.
    """
    try:
        decoded: object = json.loads(data)  # type: ignore[arg-type]  # a message of another type raises TypeError
    except (TypeError, ValueError):
        return None
    if not isinstance(decoded, dict):
        return None
    fields: dict[object, object] = decoded  # pyright: ignore[reportUnknownVariableType] - isinstance leaves the fields unknown
    items = fields.get(_KEYS)
    if not isinstance(items, list):
        return None
    listed: list[object] = items  # pyright: ignore[reportUnknownVariableType] - as above
    if not all(isinstance(key, str) for key in listed):
        return None
    return listed  # type: ignore[return-value]  # every item a str: just checked
