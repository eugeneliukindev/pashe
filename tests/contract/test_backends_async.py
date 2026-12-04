"""The contract every backend keeps; it never waits for real time to pass."""

from __future__ import annotations

import math
import sys
from typing import TYPE_CHECKING

import pytest
import redis.asyncio

from pashe.contrib.redis import AsyncRedisBackend
from pashe.errors import EntryTypeError
from tests.harness.containers import Feature
from tests.harness.helpers import open_sockets

if TYPE_CHECKING:
    from pashe.backends import AsyncBackend
    from tests.harness.containers import Endpoint

_INT64_MAX = 2**63 - 1


async def test_delete_all(async_backend: AsyncBackend) -> None:
    long = "x" * 300  # past what memcached takes in a key, which keeps its start readable
    keys = ["a", "*b", "__lock", long, f"__{long}"]
    await async_backend.set_many(dict.fromkeys(keys, b"1"))

    starred = await async_backend.delete_all("*")
    spared = await async_backend.delete_all("", but="__")

    assert (starred, spared) == (1, 2)
    assert await async_backend.get_many(keys) == [None, None, b"1", None, b"1"]


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
@pytest.mark.skipif(sys.platform != "linux", reason="counts the open sockets of the process in /proc")
async def test_closing_a_backend_over_a_cluster_closes_its_sockets(redis_cluster: Endpoint, key_prefix: str) -> None:
    before = open_sockets()
    backend = AsyncRedisBackend(
        redis.asyncio.RedisCluster.from_url(redis_cluster.url, address_remap=redis_cluster.remap, socket_timeout=1)
    )
    await backend.get(f"{key_prefix}k")

    await backend.close()

    # the sync RedisCluster of from_url leaves the sockets of its nodes open
    assert open_sockets() == before


async def test_get_set(async_backend: AsyncBackend) -> None:
    await async_backend.set("k", b"v")
    await async_backend.set("empty", b"")
    assert await async_backend.get("k") == b"v"
    assert await async_backend.get("empty") == b""
    assert await async_backend.get("missing") is None
    await async_backend.ping()


async def test_get_many(async_backend: AsyncBackend) -> None:
    await async_backend.set("a", b"1")
    await async_backend.set("c", b"3")
    assert await async_backend.get_many(["a", "b", "c"]) == [b"1", None, b"3"]
    assert await async_backend.get_many([]) == []


async def test_set_many(async_backend: AsyncBackend) -> None:
    await async_backend.set_many({}, ttl=3600)
    await async_backend.set_many({"a": b"1", "b": b"2"}, ttl=3600)
    for key in ("a", "b"):
        left = await async_backend.ttl(key)
        assert left is not None
        assert 0 < left <= 3600


async def test_add(async_backend: AsyncBackend) -> None:
    assert await async_backend.add("k", b"1")
    assert not await async_backend.add("k", b"2")
    assert await async_backend.get("k") == b"1"


async def test_add_takes_its_own_value_again(async_backend: AsyncBackend) -> None:
    await async_backend.add("k", b"1", ttl=60)

    # a retry whose first answer was lost
    again = await async_backend.add("k", b"1", ttl=60)

    assert again
    assert await async_backend.get("k") == b"1"


async def test_set_replaces_ttl(async_backend: AsyncBackend) -> None:
    await async_backend.set("k", b"1", ttl=3600)
    await async_backend.set("k", b"2")
    assert await async_backend.ttl("k") == math.inf


async def test_delete(async_backend: AsyncBackend) -> None:
    await async_backend.set_many({"a": b"1", "b": b"1", "c": b"1"})
    assert await async_backend.delete("a")
    assert not await async_backend.delete("a")
    assert await async_backend.get_many(["a", "b", "c"]) == [None, b"1", b"1"]


async def test_incr(async_backend: AsyncBackend) -> None:
    assert await async_backend.incr("n", 5) == 5
    assert await async_backend.incr("n", -7) == -2
    assert await async_backend.get("n") == b"-2"
    await async_backend.set("m", b"40")
    assert await async_backend.incr("m", 2) == 42


async def test_incr_ttl_only_on_create(async_backend: AsyncBackend) -> None:
    await async_backend.incr("n", 1, ttl=60)
    await async_backend.incr("n", 1, ttl=3600)
    left = await async_backend.ttl("n")
    assert left is not None
    assert 0 < left <= 60
    await async_backend.incr("plain", 1)
    assert await async_backend.ttl("plain") == math.inf


async def test_incr_errors(async_backend: AsyncBackend) -> None:
    await async_backend.set("json", b'{"a":1}')
    with pytest.raises(EntryTypeError):
        await async_backend.incr("json", 1)
    await async_backend.set("padded", b"01")
    with pytest.raises(EntryTypeError):
        await async_backend.incr("padded", 1)


async def test_incr_past_the_largest_integer(
    async_backend: AsyncBackend,
    request: pytest.FixtureRequest,
    store: str,
) -> None:
    if store in ("redis", "cluster") and Feature.OVERFLOW_ERROR in request.getfixturevalue(f"{store}_server").lacks:
        pytest.skip("the server answers it as it does a value that is no integer")
    await async_backend.incr("max", _INT64_MAX)
    with pytest.raises(OverflowError):
        await async_backend.incr("max", 1)
    assert await async_backend.get("max") == str(_INT64_MAX).encode()


async def test_expire_and_ttl(async_backend: AsyncBackend) -> None:
    assert await async_backend.ttl("missing") is None
    await async_backend.set("k", b"1")
    assert await async_backend.ttl("k") == math.inf
    assert await async_backend.expire("k", 60)
    left = await async_backend.ttl("k")
    assert left is not None
    assert 0 < left <= 60
    assert not await async_backend.expire("missing", 60)


async def test_delete_many(async_backend: AsyncBackend) -> None:
    await async_backend.set_many({"a": b"1", "b": b"2", "kept": b"3"})

    removed = await async_backend.delete_many(["a", "b", "b", "missing"])

    assert removed == 2
    assert await async_backend.get_many(["a", "b", "kept"]) == [None, None, b"3"]
    assert await async_backend.delete_many([]) == 0


async def test_delete_if_equals(async_backend: AsyncBackend) -> None:
    assert await async_backend.add("lock", b"me", ttl=60)
    assert not await async_backend.delete_if_equals("lock", b"other")
    assert await async_backend.delete_if_equals("lock", b"me")
    assert await async_backend.get("lock") is None
    assert not await async_backend.delete_if_equals("lock", b"me")


async def test_expire_if_equals(async_backend: AsyncBackend) -> None:
    assert not await async_backend.expire_if_equals("lock", b"me", 3600)
    await async_backend.set("lock", b"me", ttl=60)
    assert not await async_backend.expire_if_equals("lock", b"other", 3600)
    left = await async_backend.ttl("lock")
    assert left is not None
    assert left <= 60
    assert await async_backend.expire_if_equals("lock", b"me", 3600)
    left = await async_backend.ttl("lock")
    assert left is not None
    assert 60 < left <= 3600


async def test_set_if_equals(async_backend: AsyncBackend) -> None:
    assert not await async_backend.set_if_equals("bucket", b"1", b"2", ttl=60)
    await async_backend.set("bucket", b"1", ttl=60)
    assert not await async_backend.set_if_equals("bucket", b"other", b"2", ttl=3600)
    assert await async_backend.get("bucket") == b"1"

    assert await async_backend.set_if_equals("bucket", b"1", b"2", ttl=3600)

    assert await async_backend.get("bucket") == b"2"
    left = await async_backend.ttl("bucket")
    assert left is not None
    assert 60 < left <= 3600
