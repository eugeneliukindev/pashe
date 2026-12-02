"""Near caches of several processes over one shared backend: when a copy answers and when it is dropped."""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import os
import threading
import time
import warnings
from typing import TYPE_CHECKING, Never, override

import pytest
import redis.asyncio
from redis import Redis, ResponseError
from redis.cluster import RedisCluster

from pashe import Cache
from pashe._internal.backends.redis.pubsub_sync import classic_changes, sharded_changes
from pashe.backends import (
    AsyncMemoryBackend,
    AsyncNearCacheBackend,
    Backend,
    MemcachedBackend,
    MemoryBackend,
    NearCacheBackend,
    SQLiteBackend,
)
from pashe.buses import AsyncInvalidationBus, Invalidation, InvalidationBus
from pashe.contrib.redis import (
    AsyncRedisBackend,
    AsyncRedisPubSubBus,
    PubSubDelivery,
    RedisBackend,
    RedisPubSubBus,
)
from pashe.errors import BackendError, InvalidOptionsError, OneProcessWarning
from pashe.hooks import Hook, Operation
from pashe.options import Backoff, Fallback, Stampede
from tests.harness.containers import Feature
from tests.harness.helpers import MemoryBus, RecordingHook, await_subscribed, wait_subscribed

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Generator, Sequence
    from pathlib import Path

    from pashe.hooks import Failure
    from tests.harness.containers import Endpoint


_WAIT = 5.0  # seconds a message may take through Redis
# the async RedisCluster of redis-py has pub/sub from version 8, which the lowest versions run without
_ASYNC_CLUSTER_PUB_SUB = pytest.mark.skipif(
    not hasattr(redis.asyncio.RedisCluster, "pubsub"), reason="the async RedisCluster of this redis-py has no pub/sub"
)


def test_a_copy_answers_until_a_write_drops_it() -> None:
    shared = MemoryBackend()
    near = NearCacheBackend(MemoryBackend(), shared)
    shared.set("k", b"1")
    assert near.get("k") == b"1"
    shared.set("k", b"2")
    assert near.get("k") == b"1"
    near.set("k", b"3")
    assert near.get("k") == b"3"
    assert near.get_many(["k", "missing"]) == [b"3", None]


def test_a_bus_drops_the_copies_of_other_processes() -> None:
    shared, wire = MemoryBackend(), MemoryBus()
    first = NearCacheBackend(MemoryBackend(), shared, invalidation=Invalidation(wire))
    second = NearCacheBackend(MemoryBackend(), shared, invalidation=Invalidation(wire))
    wait_subscribed(first)
    wait_subscribed(second)
    first.set("k", b"1")
    assert second.get("k") == b"1"
    first.set("k", b"2")
    assert second.get("k") == b"2"
    second.get("other")
    first.delete("k")
    assert second.get("k") is None
    second.get("other")
    wire.publish(None)
    shared.set("other", b"3")
    assert second.get("other") == b"3"
    first.close()
    second.close()
    assert not wire.readers


@pytest.mark.skipif(not hasattr(os, "fork"), reason="the system has no fork")
def test_a_forked_process_drops_the_copies_of_its_parent_and_subscribes_on_its_own() -> None:
    bus, shared = _Opens(), MemoryBackend()
    near = NearCacheBackend(MemoryBackend(), shared, local_ttl=60, invalidation=Invalidation(bus))
    shared.set("k", b"old")
    near.get("k")

    with warnings.catch_warnings(action="ignore", category=DeprecationWarning):
        pid = os.fork()  # as a server that loads the application and then forks its workers
    if pid == 0:
        shared.set("k", b"new")
        os._exit(0 if near.get("k") == b"new" and bus.opened == 2 else 1)
    _, status = os.waitpid(pid, 0)
    near.close()

    assert os.waitstatus_to_exitcode(status) == 0


def test_a_bus_of_the_other_side_is_refused() -> None:
    bus = AsyncRedisPubSubBus(redis.asyncio.Redis())

    with pytest.raises(TypeError, match=r"Invalidation\.bus must be"):
        NearCacheBackend(MemoryBackend(), MemoryBackend(), invalidation=Invalidation(bus))  # type: ignore[arg-type]


def test_a_read_before_the_subscription_leaves_no_copy() -> None:
    shared, bus = MemoryBackend(), _AnswersLate()
    near = NearCacheBackend(MemoryBackend(), shared, local_ttl=60, invalidation=Invalidation(bus))
    shared.set("k", b"old")
    near.get("k")  # begins to subscribe
    near.get("k")

    shared.set("k", b"new")  # as by another process, whose message nobody receives yet
    read = near.get("k")
    bus.answer.set()
    wait_subscribed(near)

    assert read == b"new"
    near.close()


def test_a_second_event_loop_subscribes_on_its_own_and_takes_no_copy_of_the_first() -> None:
    shared, bus = AsyncMemoryBackend(), _Async()
    near = AsyncNearCacheBackend(AsyncMemoryBackend(), shared, local_ttl=60, invalidation=Invalidation(bus))

    async def first() -> None:
        await shared.set("k", b"old")
        await _until_copied(near, shared)

    async def second() -> list[bytes | None]:
        await shared.set("k", b"new")
        reads = [await near.get("k")]
        async with asyncio.timeout(_WAIT):
            while bus.opened < 2:  # noqa: ASYNC110 - polls what the task of the subscription does
                await asyncio.sleep(0)
        await asyncio.sleep(0.01)
        reads.append(await near.get("k"))
        await near.aclose()
        return reads

    asyncio.run(first())
    reads = asyncio.run(second())

    assert reads == [b"new", b"new"]
    assert bus.opened == 2


def test_a_loop_of_another_thread_reads_past_the_copies_of_the_first() -> None:
    shared, bus = AsyncMemoryBackend(), _Async()
    near = AsyncNearCacheBackend(AsyncMemoryBackend(), shared, local_ttl=60, invalidation=Invalidation(bus))

    async def other() -> bytes | None:
        await shared.set("k", b"new")
        return await near.get("k")

    async def first() -> bytes | None:
        await shared.set("k", b"old")
        await _until_copied(near, shared)
        with concurrent.futures.ThreadPoolExecutor() as threads:
            read = await asyncio.wrap_future(threads.submit(asyncio.run, other()))
        await _until_copied(near, shared)
        await near.aclose()
        return read

    assert asyncio.run(first()) == b"new"
    assert bus.opened == 1


def test_an_opened_cache_has_copies_from_its_first_read() -> None:
    shared, bus = MemoryBackend(), MemoryBus()
    shared.set("k", b"old")

    near = NearCacheBackend(MemoryBackend(), shared, local_ttl=60, invalidation=Invalidation(bus))

    with Cache(near):
        first = near.get("k")
        shared.set("k", b"new")  # as a write whose message is lost
        second = near.get("k")

    assert (first, second) == (b"old", b"old")


async def test_an_opened_async_cache_waits_for_a_bus_that_fails() -> None:
    bus, heard = _AsyncFails(), RecordingHook()
    near = AsyncNearCacheBackend(
        AsyncMemoryBackend(), AsyncMemoryBackend(), invalidation=Invalidation(bus), hooks=[heard]
    )

    await near.open()
    await near.aclose()

    assert [(failure.operation, type(failure.error)) for failure in heard.failures] == [
        (Operation.SUBSCRIBE, BackendError)
    ]


def test_local_ttl_must_be_positive() -> None:
    with pytest.raises(InvalidOptionsError):
        NearCacheBackend(MemoryBackend(), MemoryBackend(), local_ttl=0)


@pytest.fixture(params=list(PubSubDelivery))
def delivery(request: pytest.FixtureRequest) -> PubSubDelivery:
    """Each way a pub/sub bus sends that the server of the test has."""
    delivery: PubSubDelivery = request.param
    server = request.getfixturevalue("cluster_server" if "redis_cluster" in request.fixturenames else "redis_server")
    if delivery is PubSubDelivery.SHARDED and Feature.SHARDED_PUBSUB in server.lacks:
        pytest.skip("the server has no sharded pub/sub")
    return delivery


@pytest.mark.redis
def test_redis_bus(redis_url: str, delivery: PubSubDelivery) -> None:
    with Redis.from_url(redis_url, socket_timeout=1) as admin:
        admin.flushdb()
    clients = [Redis.from_url(redis_url, socket_timeout=1) for _ in range(2)]
    first, second = (
        NearCacheBackend(
            MemoryBackend(),
            RedisBackend(client),
            local_ttl=600,
            invalidation=Invalidation(RedisPubSubBus(client, channel=redis_url, delivery=delivery)),
        )
        for client in clients
    )
    first.set("k", b"1")
    wait_subscribed(second)
    # a copy now: only the bus can tell second of the next write
    assert second.get("k") == b"1"
    first.set("k", b"2")
    deadline = time.monotonic() + _WAIT
    while second.get("k") != b"2" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert second.get("k") == b"2"
    first.close()
    second.close()


@pytest.mark.redis
async def test_async_redis_bus(redis_url: str, delivery: PubSubDelivery) -> None:
    async with redis.asyncio.Redis.from_url(redis_url, socket_timeout=1) as admin:
        await admin.flushdb()
    clients = [redis.asyncio.Redis.from_url(redis_url, socket_timeout=1) for _ in range(2)]
    first, second = (
        AsyncNearCacheBackend(
            AsyncMemoryBackend(),
            AsyncRedisBackend(client),
            local_ttl=600,
            invalidation=Invalidation(AsyncRedisPubSubBus(client, channel=redis_url, delivery=delivery)),
        )
        for client in clients
    )
    await first.set("k", b"1")
    await await_subscribed(second)
    # a copy now: only the bus can tell second of the next write
    assert await second.get("k") == b"1"
    await first.set("k", b"2")
    async with asyncio.timeout(_WAIT):
        while await second.get("k") != b"2":  # noqa: ASYNC110 - polls what a message from Redis changes
            await asyncio.sleep(0.01)
    await first.aclose()
    await second.aclose()


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
def test_a_pub_sub_bus_over_a_cluster(redis_cluster: Endpoint, key_prefix: str, delivery: PubSubDelivery) -> None:
    clients = [
        RedisCluster.from_url(redis_cluster.url, address_remap=redis_cluster.remap, socket_timeout=1) for _ in range(2)
    ]
    first, second = (
        NearCacheBackend(
            MemoryBackend(),
            RedisBackend(client),
            local_ttl=600,
            invalidation=Invalidation(RedisPubSubBus(client, channel=key_prefix, delivery=delivery)),
        )
        for client in clients
    )
    key = f"{key_prefix}k"
    first.set(key, b"1")
    wait_subscribed(second)
    # a copy now: only the bus can tell second of the next write
    assert second.get(key) == b"1"

    first.set(key, b"2")
    deadline = time.monotonic() + _WAIT
    while second.get(key) != b"2" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert second.get(key) == b"2"
    first.close()
    second.close()


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
@_ASYNC_CLUSTER_PUB_SUB
async def test_an_async_pub_sub_bus_over_a_cluster(
    redis_cluster: Endpoint, key_prefix: str, delivery: PubSubDelivery
) -> None:
    clients = [
        redis.asyncio.RedisCluster.from_url(redis_cluster.url, address_remap=redis_cluster.remap, socket_timeout=1)
        for _ in range(2)
    ]
    first, second = (
        AsyncNearCacheBackend(
            AsyncMemoryBackend(),
            AsyncRedisBackend(client),
            local_ttl=600,
            invalidation=Invalidation(AsyncRedisPubSubBus(client, channel=key_prefix, delivery=delivery)),
        )
        for client in clients
    )
    key = f"{key_prefix}k"
    await first.set(key, b"1")
    await await_subscribed(second)
    # a copy now: only the bus can tell second of the next write
    assert await second.get(key) == b"1"

    await first.set(key, b"2")
    async with asyncio.timeout(_WAIT):
        while await second.get(key) != b"2":  # noqa: ASYNC110 - polls what a message from Redis changes
            await asyncio.sleep(0.01)
    await first.aclose()
    await second.aclose()


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
@_ASYNC_CLUSTER_PUB_SUB
async def test_an_async_pub_sub_bus_subscribes_over_a_cluster_it_has_not_used_yet(
    redis_cluster: Endpoint, key_prefix: str
) -> None:
    client = redis.asyncio.RedisCluster.from_url(redis_cluster.url, address_remap=redis_cluster.remap, socket_timeout=1)
    bus = AsyncRedisPubSubBus(client, channel=key_prefix)
    heard: list[list[str] | None] = []

    async def follow() -> None:
        async for keys in bus.subscribe():
            heard.append(keys)  # noqa: PERF401 - the stream never ends, and the test reads heard meanwhile

    following = asyncio.create_task(follow())
    async with asyncio.timeout(_WAIT):
        while ["k"] not in heard:
            await bus.publish(["k"])
            await asyncio.sleep(0.05)
    following.cancel()
    await asyncio.wait({following})
    await client.aclose()


def test_a_pub_sub_bus_refuses_an_async_cluster_without_pub_sub(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(redis.asyncio.RedisCluster, "pubsub", raising=False)
    client = redis.asyncio.RedisCluster(host="localhost", port=6379)

    with pytest.raises(InvalidOptionsError, match="redis-py 8 or later"):
        AsyncRedisPubSubBus(client)


def test_a_near_cache_over_a_backend_of_this_process_warns() -> None:
    with pytest.warns(OneProcessWarning, match="the copies add nothing"):
        NearCacheBackend(MemoryBackend(), MemoryBackend())


def test_a_near_cache_over_a_backend_other_processes_see_is_taken_as_it_is(tmp_path: Path) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        near = NearCacheBackend(MemoryBackend(), SQLiteBackend(tmp_path / "cache.db"))

    assert near.shared_by_processes
    near.close()


@pytest.mark.parametrize("make", [MemoryBackend, lambda: SQLiteBackend(":memory:")], ids=["memory", "sqlite in memory"])
def test_a_backend_of_this_process_says_so(make: Callable[[], Backend]) -> None:
    backend = make()

    assert not backend.shared_by_processes
    backend.close()


def test_a_backend_over_a_server_is_seen_by_other_processes() -> None:
    assert MemcachedBackend("localhost").shared_by_processes


@pytest.mark.redis
def test_a_near_cache_tells_an_error_of_dropping_what_its_redis_bus_heard(redis_url: str, key_prefix: str) -> None:
    client = Redis.from_url(redis_url, socket_timeout=1)
    heard = RecordingHook()
    bus = RedisPubSubBus(client, channel=key_prefix)
    near = NearCacheBackend(
        MemoryBackend(), RedisBackend(client), invalidation=Invalidation(bus), hooks=[_ClearFails(), heard]
    )
    client.set(f"{key_prefix}k", b"1")
    near.get(f"{key_prefix}k")

    RedisPubSubBus(client, channel=key_prefix).publish(None)
    _wait_for(lambda: bool(heard.failures))
    near.close()

    assert (heard.failures[0].operation, type(heard.failures[0].error)) == (Operation.SUBSCRIBE, ValueError)


@pytest.mark.redis
async def test_an_async_near_cache_tells_an_error_of_dropping_what_its_redis_bus_heard(
    redis_url: str,
    key_prefix: str,
) -> None:
    client = redis.asyncio.Redis.from_url(redis_url, socket_timeout=1)
    heard = RecordingHook()
    bus = AsyncRedisPubSubBus(client, channel=key_prefix)
    near = AsyncNearCacheBackend(
        AsyncMemoryBackend(), AsyncRedisBackend(client), invalidation=Invalidation(bus), hooks=[_ClearFails(), heard]
    )

    await client.set(f"{key_prefix}k", b"1")
    await near.get(f"{key_prefix}k")
    async with asyncio.timeout(_WAIT):
        while not heard.failures:  # noqa: ASYNC110 - polls what the task of the subscription records
            await asyncio.sleep(0.01)
    await near.aclose()

    assert (heard.failures[0].operation, type(heard.failures[0].error)) == (Operation.SUBSCRIBE, ValueError)


@pytest.mark.redis
async def test_an_async_redis_pub_sub_bus_keeps_its_copies_through_a_quiet_longer_than_socket_timeout(
    redis_url: str,
    key_prefix: str,
) -> None:
    client = redis.asyncio.Redis.from_url(redis_url, socket_timeout=0.1)
    counted = _CountsClears()
    bus = AsyncRedisPubSubBus(client, channel=key_prefix)
    near = AsyncNearCacheBackend(
        AsyncMemoryBackend(), AsyncRedisBackend(client), invalidation=Invalidation(bus), hooks=[counted]
    )

    await client.set(f"{key_prefix}k", b"1")
    await near.get(f"{key_prefix}k")
    # no message: a read that failed after socket_timeout would drop them again
    await asyncio.sleep(0.5)
    await near.aclose()

    assert counted.clears == 1


def test_a_write_that_changes_nothing_is_not_published() -> None:
    sent: list[list[str] | None] = []

    class Counting(MemoryBus):
        @override
        def publish(self, keys: Sequence[str] | None, /) -> None:
            sent.append(None if keys is None else list(keys))

    near = NearCacheBackend(MemoryBackend(), MemoryBackend(), invalidation=Invalidation(Counting()))
    assert near.add("lock", b"me", ttl=10)
    assert not near.add("lock", b"other", ttl=10)
    assert not near.delete_if_equals("lock", b"other")
    assert not near.delete("missing")
    assert near.delete_if_equals("lock", b"me")
    assert sent == [["lock"], ["lock"]]


@pytest.mark.filterwarnings("ignore::pashe.errors.OneProcessWarning")
def test_the_load_lock_of_a_cache_goes_past_the_bus() -> None:
    sent: list[list[str] | None] = []

    class Counting(MemoryBus):
        @override
        def publish(self, keys: Sequence[str] | None, /) -> None:
            sent.append(None if keys is None else list(keys))

    cache = Cache(NearCacheBackend(MemoryBackend(), MemoryBackend(), invalidation=Invalidation(Counting())))

    @cache(ttl=60, key="answer", stampede=Stampede(lock_ttl=5))
    def answer() -> int:
        return 42

    assert answer() == 42
    published = [key for keys in sent for key in keys or []]
    assert "answer" in published
    assert not [key for key in published if key.startswith("__load_lock:")]


def test_a_pub_sub_bus_over_a_redis_that_is_down_lets_the_cache_answer() -> None:
    # nothing listens on port 1
    client = Redis(host="127.0.0.1", port=1, socket_timeout=0.2, socket_connect_timeout=0.2)
    failures: list[Failure] = []
    near = NearCacheBackend(MemoryBackend(), RedisBackend(client), invalidation=Invalidation(RedisPubSubBus(client)))
    cache = Cache(near, hooks=[RecordingHook(failures=failures)], fallback=Fallback(MemoryBackend()))

    @cache(ttl=60)
    def answer() -> int:
        return 42

    assert answer() == 42
    assert all(isinstance(failure.error, BackendError) for failure in failures)
    assert failures


@pytest.mark.redis
def test_near_caches_that_share_a_pub_sub_bus_hear_every_write_of_each_other(redis_url: str, key_prefix: str) -> None:
    client = Redis.from_url(redis_url, socket_timeout=1)
    bus = RedisPubSubBus(client, channel=key_prefix)
    heard_mine: list[list[str] | None] = []
    heard_theirs: list[list[str] | None] = []
    streams = [bus.subscribe() for _ in range(2)]
    for stream in streams:
        assert next(stream) is None

    bus.publish(["k"])
    for stream, heard in zip(streams, (heard_mine, heard_theirs), strict=True):
        deadline = time.monotonic() + _WAIT
        while ["k"] not in heard and time.monotonic() < deadline:
            heard.append(next(stream))

    assert ["k"] in heard_theirs
    # its own too: the copy of the writer goes, and is read again
    assert ["k"] in heard_mine
    for stream in streams:
        stream.close()
    client.close()


def test_a_near_cache_tells_a_failure_of_its_bus_and_follows_it_again() -> None:
    bus, heard, shared = _BreaksOnce(), RecordingHook(), MemoryBackend()
    near = NearCacheBackend(MemoryBackend(), shared, invalidation=Invalidation(bus), hooks=[heard])
    shared.set("k", b"old")

    assert near.get("k") == b"old"
    _wait_for(lambda: bus.readers == 1)
    shared.set("k", b"new")
    bus.publish(["k"])

    assert near.get("k") == b"new"
    assert [(failure.operation, type(failure.error)) for failure in heard.failures] == [
        (Operation.SUBSCRIBE, RuntimeError)
    ]
    near.close()


def test_a_read_after_close_subscribes_to_no_bus() -> None:
    bus, shared = _Opens(), MemoryBackend()
    near = NearCacheBackend(MemoryBackend(), shared, invalidation=Invalidation(bus))
    shared.set("k", b"v")
    near.close()

    near.get("k")

    assert bus.opened == 0


def test_a_sharded_subscription_is_lost_once_its_slot_moved() -> None:
    changes = sharded_changes(_MovesTheSlot(), "c")  # type: ignore[arg-type]

    assert next(changes) is None
    with pytest.raises(BackendError, match="the slot of c moved"):
        next(changes)


def test_a_subscription_is_subscribed_once_redis_says_so_and_again_after_redis_py_reconnected() -> None:
    changes = classic_changes(_ConfirmsLate(), "c")  # type: ignore[arg-type]

    heard = [next(changes) for _ in range(4)]

    assert heard == [[], None, ["k"], None]
    changes.close()


def test_a_pub_sub_subscription_that_lost_its_connection_is_an_outage() -> None:
    changes = classic_changes(_Refuses(redis.ConnectionError("lost")), "c")  # type: ignore[arg-type]

    with pytest.raises(BackendError):
        next(changes)


def test_a_near_cache_keeps_no_copy_while_its_bus_is_lost_and_subscribes_again() -> None:
    bus, heard, shared = _IsLost(), RecordingHook(), MemoryBackend()
    invalidation = Invalidation(bus, resubscribe=Backoff(first=0.01))
    near = NearCacheBackend(MemoryBackend(), shared, local_ttl=60, invalidation=invalidation, hooks=[heard])
    shared.set("k", b"1")
    wait_subscribed(near)
    near.get("k")
    copied = near.get("k")

    bus.down = True
    _wait_for(lambda: bool(heard.failures))
    near.get("k")
    shared.set("k", b"2")
    while_lost = near.get("k")
    bus.down = False
    wait_subscribed(near)
    back = near.get("k")
    near.close()

    assert (copied, while_lost, back) == (b"1", b"2", b"2")
    assert {(failure.operation, type(failure.error)) for failure in heard.failures} == {
        (Operation.SUBSCRIBE, BackendError)
    }


def test_a_pub_sub_subscription_raises_what_no_reconnect_fixes() -> None:
    changes = classic_changes(_Refuses(ResponseError("NOPERM this user has no permissions")), "c")  # type: ignore[arg-type]

    with pytest.raises(ResponseError):
        next(changes)


def test_a_drop_the_bus_missed_drops_every_copy_of_the_others_once_it_works() -> None:
    bus = _Flaky()
    near = NearCacheBackend(MemoryBackend(), MemoryBackend(), invalidation=Invalidation(bus))
    bus.down = True
    near.set("a", b"1")

    bus.down = False
    near.set("b", b"1")
    near.set("c", b"1")

    assert bus.sent == [None, ["b"], ["c"]]


def test_a_publish_that_fails_goes_to_the_hooks() -> None:
    bus, hook = _Flaky(), RecordingHook()
    near = NearCacheBackend(MemoryBackend(), MemoryBackend(), invalidation=Invalidation(bus), hooks=[hook])
    bus.down = True

    near.set("a", b"1")

    assert [(failure.operation, failure.key) for failure in hook.failures] == [(Operation.PUBLISH, "a")]


def test_a_drop_that_lands_during_a_copy_leaves_no_stale_copy() -> None:
    wire, shared = MemoryBus(), MemoryBackend()
    local = _DroppedWhileCopied(wire)
    near = NearCacheBackend(local, shared, invalidation=Invalidation(wire))
    wait_subscribed(near)
    shared.set("k", b"old")

    near.get("k")

    assert local.get("k") is None


@pytest.mark.redis
def test_a_pub_sub_bus_that_reconnects_on_its_own_drops_every_copy(redis_url: str, key_prefix: str) -> None:
    client = Redis.from_url(redis_url, client_name=key_prefix, socket_timeout=1)
    near = NearCacheBackend(
        MemoryBackend(),
        RedisBackend(client),
        local_ttl=60,
        invalidation=Invalidation(RedisPubSubBus(client, channel=key_prefix)),
    )
    key = f"{key_prefix}k"
    client.set(key, b"old")
    assert near.get(key) == b"old"
    # the subscription waits on the socket, past the reconnect of its first read
    time.sleep(1.5)

    _write_while_disconnected(redis_url, key_prefix, key)

    _wait_for(lambda: near.get(key) == b"new")
    near.close()


@pytest.mark.redis
async def test_an_async_pub_sub_bus_that_reconnects_on_its_own_drops_every_copy(
    redis_url: str, key_prefix: str
) -> None:
    client = redis.asyncio.Redis.from_url(redis_url, client_name=key_prefix, socket_timeout=1)
    near = AsyncNearCacheBackend(
        AsyncMemoryBackend(),
        AsyncRedisBackend(client),
        local_ttl=60,
        invalidation=Invalidation(AsyncRedisPubSubBus(client, channel=key_prefix)),
    )
    key = f"{key_prefix}k"
    await client.set(key, b"old")
    assert await near.get(key) == b"old"
    # it subscribes on the first read, then waits on the socket
    await asyncio.sleep(1.5)

    _write_while_disconnected(redis_url, key_prefix, key)

    async with asyncio.timeout(_WAIT):
        while await near.get(key) != b"new":  # noqa: ASYNC110 - polls what the reconnect changes
            await asyncio.sleep(0.01)
    await near.aclose()


class _ClearFails(Hook):
    # a hook with a bug: every drop of every copy raises in the subscription to the bus
    __slots__ = ()

    @override
    def on_near_clear(self) -> None:
        msg = "a bug of a hook"
        raise ValueError(msg)


class _CountsClears(Hook):
    __slots__ = ("clears",)

    def __init__(self) -> None:
        self.clears = 0

    @override
    def on_near_clear(self) -> None:
        self.clears += 1


class _BreaksOnce(MemoryBus):
    """A bus whose stream fails the first time it is opened, as a bus with a bug."""

    def __init__(self) -> None:
        super().__init__()

        self.opened = 0

    @override
    def subscribe(self) -> Generator[list[str] | None]:
        self.opened += 1
        return self._broken() if self.opened == 1 else super().subscribe()

    def _broken(self) -> Generator[list[str] | None]:
        if self.opened == 1:
            msg = "a bug of the bus"
            raise RuntimeError(msg)
        yield None


class _IsLost(MemoryBus):
    """A bus whose connection is lost while down is set."""

    def __init__(self) -> None:
        super().__init__()

        self.down = False

    @override
    def subscribe(self) -> Generator[list[str] | None]:
        with contextlib.closing(super().subscribe()) as stream:
            while not self.down:
                yield next(stream)
        msg = "the bus is down"
        raise BackendError(msg)


class _AnswersLate(MemoryBus):
    """A bus that is subscribed to only once answer is set, as one over a slow network."""

    def __init__(self) -> None:
        super().__init__()

        self.answer = threading.Event()

    @override
    def subscribe(self) -> Generator[list[str] | None]:
        while not self.answer.wait(0.01):
            yield []
        yield from super().subscribe()


class _Async(AsyncInvalidationBus):
    """A bus on which nothing changes; it counts its subscriptions."""

    def __init__(self) -> None:
        self.opened = 0

    @override
    async def publish(self, keys: Sequence[str] | None, /) -> None: ...

    @override
    async def subscribe(self) -> AsyncGenerator[list[str] | None]:
        self.opened += 1
        yield None
        await asyncio.Event().wait()


class _AsyncFails(_Async):
    """A bus whose subscription fails at once, as one whose server is down."""

    @override
    async def subscribe(self) -> AsyncGenerator[list[str] | None]:
        if self.opened >= 0:
            msg = "the bus is down"
            raise BackendError(msg)
        yield None


class _Opens(MemoryBus):
    """A bus that counts how many times a near cache subscribed to it."""

    def __init__(self) -> None:
        super().__init__()

        self.opened = 0

    @override
    def subscribe(self) -> Generator[list[str] | None]:
        self.opened += 1
        return super().subscribe()


class _Refuses:
    """A client of Redis whose every subscription fails with error."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def pubsub(self, **_options: object) -> Never:
        raise self.error


class _ConfirmsLate:
    """A client of one Redis that confirms a subscription after a poll, and once more: redis-py subscribed again."""

    def __init__(self) -> None:
        self.replies: list[dict[str, object] | None] = [
            None,
            {"type": "subscribe", "data": 1},
            {"type": "message", "data": '{"keys": ["k"]}'},
            {"type": "subscribe", "data": 1},
        ]

    @contextlib.contextmanager
    def pubsub(self) -> Generator[_ConfirmsLate]:
        yield self

    def subscribe(self, _channel: str) -> None:
        """Send alone, as redis-py does: the reply is a message."""

    def get_message(self, *, timeout: float) -> dict[str, object] | None:  # noqa: ARG002 - as redis-py takes it
        return self.replies.pop(0)


class _MovesTheSlot:
    """A client of one Redis whose shard channel moves once: Redis drops the subscriber with a sunsubscribe."""

    def __init__(self) -> None:
        self.replies: list[dict[str, object]] = [{"type": "ssubscribe", "data": 1}, {"type": "sunsubscribe", "data": 0}]

    @contextlib.contextmanager
    def pubsub(self) -> Generator[_MovesTheSlot]:
        yield self

    def ssubscribe(self, _channel: str) -> None:
        """Send alone, as redis-py does: the reply is a message."""

    def get_message(self, *, timeout: float) -> dict[str, object] | None:  # noqa: ARG002 - as redis-py takes it
        return self.replies.pop(0)


class _Flaky(InvalidationBus):
    """A bus whose next publish fails while down is set; it keeps what went through."""

    def __init__(self) -> None:
        self.down = False
        self.sent: list[list[str] | None] = []

    @override
    def publish(self, keys: Sequence[str] | None, /) -> None:
        if self.down:
            msg = "the bus is down"
            raise BackendError(msg)
        self.sent.append(None if keys is None else list(keys))

    @override
    def subscribe(self) -> Generator[list[str] | None]:
        yield from ()


class _DroppedWhileCopied(MemoryBackend):
    """A local backend over which a drop of another thread lands while a copy is being stored."""

    def __init__(self, wire: MemoryBus) -> None:
        super().__init__()

        self.wire = wire

    @override
    def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        # the subscription thread drops key before this copy is stored
        self.wire.publish([key])
        super().set(key, value, ttl=ttl)


def _wait_for(done: Callable[[], bool]) -> None:
    deadline = time.monotonic() + _WAIT
    while not done() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert done()


async def _until_copied(near: AsyncNearCacheBackend, shared: AsyncMemoryBackend) -> None:
    """Wait until near answers with a copy, past what shared has."""
    async with asyncio.timeout(_WAIT):
        while True:
            read = await near.get("k")
            await shared.set("k", b"" if read is None else read + b"+")
            if await near.get("k") == read:
                return
            await asyncio.sleep(0)


def _is_copied(near: NearCacheBackend, shared: MemoryBackend) -> bool:
    """Whether near answers with a copy, past what shared has."""
    read = near.get("k")
    shared.set("k", b"" if read is None else read + b"+")
    return near.get("k") == read


def _write_while_disconnected(
    redis_url: str,
    name: str,
    key: str,
) -> None:
    """Drop the pub/sub connection of the client named name and write key at once, so its message is lost."""
    with Redis.from_url(redis_url, socket_timeout=1) as admin:
        [subscriber] = [client["id"] for client in admin.client_list(_type="pubsub") if client["name"] == name]
        with admin.pipeline(transaction=True) as both:
            both.client_kill_filter(_id=subscriber)
            both.set(key, b"new")
            both.execute()
