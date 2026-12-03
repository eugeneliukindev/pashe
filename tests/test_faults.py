"""A network that fails as a real one does, through Toxiproxy: slow, silent, cut, or in drips, not a closed port."""

from __future__ import annotations

import time
import urllib.parse
from typing import TYPE_CHECKING

import pytest
import redis
import redis.asyncio
import redis.asyncio.retry
from redis.backoff import NoBackoff
from redis.retry import Retry

from pashe.contrib.redis import AsyncRedisBackend, RedisBackend
from pashe.errors import BackendError
from tests.harness.helpers import call, close

if TYPE_CHECKING:
    from tests.harness.helpers import EitherBackend, Side
    from tests.harness.toxiproxy import Toxiproxy

# the default timeout of a memcached backend, and the one each Redis client here takes
_TIMEOUT_SECONDS = 1


def _redis(side: Side, address: tuple[str, int]) -> EitherBackend:
    host, port = address
    if side.is_async:
        retry = redis.asyncio.retry.Retry(NoBackoff(), retries=0)
        return AsyncRedisBackend(
            redis.asyncio.Redis(host=host, port=port, socket_timeout=_TIMEOUT_SECONDS, retry=retry)
        )
    return RedisBackend(
        redis.Redis(host=host, port=port, socket_timeout=_TIMEOUT_SECONDS, retry=Retry(NoBackoff(), retries=0))
    )


def _address(url: str) -> tuple[str, int]:
    parts = urllib.parse.urlsplit(url)
    return parts.hostname or "", parts.port or 0


@pytest.mark.redis
async def test_a_redis_that_stops_answering_fails_the_call_within_its_timeout(
    side: Side,
    redis_url: str,
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(_address(redis_url)) as proxy:
        backend = _redis(side, proxy.address)
        await call(backend.set, "silent", b"1")

        with proxy.toxic("timeout", timeout=0):
            started = time.monotonic()
            with pytest.raises(BackendError):
                await call(backend.get, "silent")
            waited = time.monotonic() - started
        await close(backend)

    assert waited < _TIMEOUT_SECONDS * 3


@pytest.mark.redis
async def test_a_redis_that_cuts_the_connection_mid_answer_fails_the_call_and_the_next_one_reconnects(
    side: Side,
    redis_url: str,
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(_address(redis_url)) as proxy:
        backend = _redis(side, proxy.address)
        await call(backend.set, "big", b"x" * 100_000)

        with proxy.toxic("limit_data", bytes=1000), pytest.raises(BackendError):
            await call(backend.get, "big")
        answered = await call(backend.get, "big")
        await close(backend)

    assert answered == b"x" * 100_000


@pytest.mark.memcached
async def test_memcached_reads_an_answer_that_comes_in_drips(
    side: Side,
    memcached_address: tuple[str, int],
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(memcached_address) as proxy:
        backend = side.memcached(*proxy.address)
        values = {f"drip:{number}": bytes(range(256)) * (number + 1) for number in range(3)}
        await call(backend.set_many, values)

        with proxy.toxic("slicer", average_size=7, size_variation=6, delay=0):
            answered = await call(backend.get_many, list(values))
        await close(backend)

    assert answered == list(values.values())


@pytest.mark.memcached
async def test_memcached_cut_mid_value_fails_the_call_instead_of_a_short_value(
    side: Side,
    memcached_address: tuple[str, int],
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(memcached_address) as proxy:
        backend = side.memcached(*proxy.address)
        await call(backend.set, "long", b"y" * 50_000)

        with proxy.toxic("limit_data", bytes=2000), pytest.raises(BackendError):
            await call(backend.get, "long")
        answered = await call(backend.get, "long")
        await close(backend)

    assert answered == b"y" * 50_000


@pytest.mark.memcached
async def test_memcached_that_stops_answering_fails_the_call_within_its_timeout(
    side: Side,
    memcached_address: tuple[str, int],
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(memcached_address) as proxy:
        backend = side.memcached(*proxy.address)
        await call(backend.set, "silent", b"1")

        with proxy.toxic("timeout", timeout=0):
            started = time.monotonic()
            with pytest.raises(BackendError):
                await call(backend.get, "silent")
            waited = time.monotonic() - started
        await close(backend)

    assert waited < _TIMEOUT_SECONDS * 3
