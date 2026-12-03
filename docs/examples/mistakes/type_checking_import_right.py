from __future__ import annotations

from datetime import date

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJSONCodec

cache = Cache(MemoryBackend(), codec=MsgspecJSONCodec())


@cache(ttl=60, key="birthday:{user_id}")
def get_birthday(user_id: int) -> date:
    return date(1815, 12, 10)
