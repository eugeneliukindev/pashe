"""A Redis backend refuses a client it could not work with, before any call."""

from __future__ import annotations

import pytest
from redis import Redis

from pashe.contrib.redis import RedisBackend
from pashe.errors import InvalidOptionsError


def test_redis_needs_bytes() -> None:
    with pytest.raises(InvalidOptionsError):
        RedisBackend(Redis(decode_responses=True, socket_timeout=1))


def test_redis_needs_a_timeout() -> None:
    with pytest.raises(InvalidOptionsError, match="socket_timeout"):
        RedisBackend(Redis(socket_timeout=None))
