"""What every bus carries: the keys that changed, as JSON."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

IDLE_SECONDS: Final = 1.0  # how often a bus that hears nothing looks around, and a sync one lets its reader stop
_KEYS: Final = "keys"


def encode_message(keys: Sequence[str] | None) -> str:
    return json.dumps({_KEYS: keys and list(keys)})


def decode_message(data: object) -> list[str] | None:
    """The keys of a message.

    None for every key, for a reply to subscribing, whose data is a number, and for a message
    pashe cannot read: each drops every copy. A message of an older pashe also names its sender: it is not read.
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


def encode_messages(keys: Sequence[str] | None, *, max_bytes: int) -> Generator[str]:
    """As encode_message, in as many messages as it takes for each to fit; one key too long alone is every key."""
    message = encode_message(keys)
    if len(message.encode()) <= max_bytes:
        yield message
    elif keys is None or len(keys) == 1:
        yield encode_message(None)
    else:
        half = len(keys) // 2
        yield from encode_messages(keys[:half], max_bytes=max_bytes)
        yield from encode_messages(keys[half:], max_bytes=max_bytes)
