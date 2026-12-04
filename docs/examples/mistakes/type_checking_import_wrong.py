from __future__ import annotations

from typing import TYPE_CHECKING

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJSONCodec

if TYPE_CHECKING:
    from datetime import date  # for the type checker alone: at run time date doesn't exist

cache = Cache(MemoryBackend(), codec=MsgspecJSONCodec())
