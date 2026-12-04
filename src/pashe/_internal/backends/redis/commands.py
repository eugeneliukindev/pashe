"""What a client of Redis or Valkey sends, whatever library it is: the scripts and the units of a TTL."""

from __future__ import annotations

import math
from typing import Final

from pashe._internal.units import MILLISECONDS_PER_SECOND

# Compare-and-delete, compare-and-expire and compare-and-set: each acts only on the value the caller saw.
DELETE_IF_EQUALS: Final = """
if redis.call("GET", KEYS[1]) == ARGV[1] then return redis.call("DEL", KEYS[1]) end
return 0
"""
EXPIRE_IF_EQUALS: Final = """
if redis.call("GET", KEYS[1]) == ARGV[1] then return redis.call("PEXPIRE", KEYS[1], ARGV[2]) end
return 0
"""
SET_IF_EQUALS: Final = """
if redis.call("GET", KEYS[1]) ~= ARGV[1] then return 0 end
if ARGV[3] == "" then redis.call("SET", KEYS[1], ARGV[2]) else redis.call("SET", KEYS[1], ARGV[2], "PX", ARGV[3]) end
return 1
"""

# SET NX, but a key that holds this very value takes it again: a client retries a SET whose answer
# a dropped connection lost, and NX alone would answer that the key is taken, by the caller itself.
ADD: Final = """
local current = redis.call("GET", KEYS[1])
if current and current ~= ARGV[1] then return 0 end
if ARGV[2] == "" then redis.call("SET", KEYS[1], ARGV[1]) else redis.call("SET", KEYS[1], ARGV[1], "PX", ARGV[2]) end
return 1
"""

# Count in a key made with a TTL when it is missing: one key, so on a cluster one node runs it whole.
INCR_WITH_TTL: Final = """
redis.call("SET", KEYS[1], "0", "PX", ARGV[2], "NX")
return redis.call("INCRBY", KEYS[1], ARGV[1])
"""

_NO_KEY: Final = -2  # what PTTL answers for a missing key
_NO_EXPIRY: Final = -1  # what PTTL answers for a key without a TTL


def px(ttl: float | None) -> int | None:
    return None if ttl is None else milliseconds(ttl)


def milliseconds(ttl: float) -> int:
    return max(1, math.ceil(ttl * MILLISECONDS_PER_SECOND))


def seconds_left(pttl: int) -> float | None:
    if pttl == _NO_KEY:
        return None
    if pttl == _NO_EXPIRY:
        return math.inf
    return pttl / MILLISECONDS_PER_SECOND
