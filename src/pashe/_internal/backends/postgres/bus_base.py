from __future__ import annotations

from typing import Final

from pashe._internal.checks import validate_type
from pashe.errors import InvalidOptionsError

NOTIFY: Final = "SELECT pg_notify(%s, %s)"
MAX_PAYLOAD_BYTES: Final = 7999  # of the payload of a NOTIFY
_MAX_CHANNEL_BYTES: Final = 63  # of a name of Postgres: it cuts a longer one, so two could be one


def parse_channel(channel: str) -> str:
    validate_type("channel", channel, str)

    if not 0 < len(channel.encode()) <= _MAX_CHANNEL_BYTES:
        msg = f"channel is {channel!r}: from 1 to {_MAX_CHANNEL_BYTES} bytes"
        raise InvalidOptionsError(msg)
    return channel
