"""A network that fails as a real one does, through Toxiproxy: slow, silent, cut, or in drips, not a closed port."""

from __future__ import annotations

import time
import urllib.parse
from typing import TYPE_CHECKING

import pytest
import redis.asyncio
import redis.asyncio.retry
from redis.backoff import NoBackoff

from pashe.backends import AsyncMemcachedBackend
from pashe.contrib.redis import AsyncRedisBackend
from pashe.errors import BackendError

if TYPE_CHECKING:
    from tests.harness.toxiproxy import Toxiproxy

# the default timeout of a memcached backend, and the one each Redis client here takes
_TIMEOUT_SECONDS = 1


@pytest.mark.redis
async def test_a_redis_that_stops_answering_fails_the_call_within_its_timeout(
    redis_url: str,
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(_address(redis_url)) as proxy:
        backend = _redis(proxy.address)
        await backend.set("silent", b"1")

        with proxy.toxic("timeout", timeout=0):
            started = time.monotonic()
            with pytest.raises(BackendError):
                await backend.get("silent")
            waited = time.monotonic() - started
        await backend.close()

    assert waited < _TIMEOUT_SECONDS * 3


@pytest.mark.redis
async def test_a_redis_that_cuts_the_connection_mid_answer_fails_the_call_and_the_next_one_reconnects(
    redis_url: str,
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(_address(redis_url)) as proxy:
        backend = _redis(proxy.address)
        await backend.set("big", b"x" * 100_000)

        with proxy.toxic("limit_data", bytes=1000), pytest.raises(BackendError):
            await backend.get("big")
        answered = await backend.get("big")
        await backend.close()

    assert answered == b"x" * 100_000


@pytest.mark.memcached
async def test_memcached_reads_an_answer_that_comes_in_drips(
    memcached_address: tuple[str, int],
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(memcached_address) as proxy:
        host, port = proxy.address
        backend = AsyncMemcachedBackend(host, port=port)
        values = {f"drip:{number}": bytes(range(256)) * (number + 1) for number in range(3)}
        await backend.set_many(values)

        with proxy.toxic("slicer", average_size=7, size_variation=6, delay=0):
            answered = await backend.get_many(list(values))
        await backend.close()

    assert answered == list(values.values())


@pytest.mark.memcached
async def test_memcached_cut_mid_value_fails_the_call_instead_of_a_short_value(
    memcached_address: tuple[str, int],
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(memcached_address) as proxy:
        host, port = proxy.address
        backend = AsyncMemcachedBackend(host, port=port)
        await backend.set("long", b"y" * 50_000)

        with proxy.toxic("limit_data", bytes=2000), pytest.raises(BackendError):
            await backend.get("long")
        answered = await backend.get("long")
        await backend.close()

    assert answered == b"y" * 50_000


@pytest.mark.memcached
async def test_memcached_that_stops_answering_fails_the_call_within_its_timeout(
    memcached_address: tuple[str, int],
    toxiproxy: Toxiproxy,
) -> None:
    with toxiproxy.proxy(memcached_address) as proxy:
        host, port = proxy.address
        backend = AsyncMemcachedBackend(host, port=port)
        await backend.set("silent", b"1")

        with proxy.toxic("timeout", timeout=0):
            started = time.monotonic()
            with pytest.raises(BackendError):
                await backend.get("silent")
            waited = time.monotonic() - started
        await backend.close()

    assert waited < _TIMEOUT_SECONDS * 3


def _redis(address: tuple[str, int]) -> AsyncRedisBackend:
    host, port = address
    retry = redis.asyncio.retry.Retry(NoBackoff(), retries=0)
    return AsyncRedisBackend(redis.asyncio.Redis(host=host, port=port, socket_timeout=_TIMEOUT_SECONDS, retry=retry))


def _address(url: str) -> tuple[str, int]:
    parts = urllib.parse.urlsplit(url)
    return parts.hostname or "", parts.port or 0
