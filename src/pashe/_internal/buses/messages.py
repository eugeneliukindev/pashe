"""What every bus carries: the keys that changed, as JSON."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

type Changes = list[str] | None
"""The keys that changed, as a bus carries them; None for every key, as after a reconnect."""

IDLE_SECONDS: Final = 1.0  # how often a bus that hears nothing looks around, and a sync one lets its reader stop
_KEYS: Final = "keys"  # the field decode_message matches by its literal


def encode_message(keys: Sequence[str] | None) -> str:
    return json.dumps({_KEYS: keys and list(keys)})


def decode_message(data: object) -> Changes:
    """The keys of a message.

    None for every key: for a reply to subscribing, whose data is a number, and for a message pashe cannot read.
    """
    try:
        decoded: object = json.loads(data)  # type: ignore[arg-type]  # a message of another type raises TypeError
    except (TypeError, ValueError):
        return None

    match decoded:
        case {"keys": list() as keys} if all(isinstance(key, str) for key in keys):  # pyright: ignore[reportUnknownVariableType] - each a str: just checked  # pyrefly: ignore[not-callable]  # a mapping pattern of an object: pyrefly reads it as Never
            return keys  # pyright: ignore[reportUnknownVariableType]
        case _:
            return None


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
