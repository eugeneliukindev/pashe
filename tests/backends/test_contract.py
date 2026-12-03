"""The contract every backend keeps; it never waits for real time to pass."""

from __future__ import annotations

import asyncio
import math
import re
import sys
from typing import TYPE_CHECKING

import pytest
from hypothesis import settings, strategies
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test
from redis import Redis

from pashe.backends import Backend
from pashe.contrib.redis import RedisBackend
from pashe.errors import EntryTypeError, InvalidOptionsError
from tests.harness.containers import Feature
from tests.harness.helpers import call, close, open_sockets
from tests.harness.stores import SERVED, STORE_PARAMS, STORES

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from pashe.backends import AsyncBackend
    from tests.harness.containers import Endpoint
    from tests.harness.helpers import EitherBackend, Side

_INT64_MAX = 2**63 - 1


@pytest.fixture(params=[*STORE_PARAMS, "near"])
async def backend(
    request: pytest.FixtureRequest,
    side: Side,
    key_prefix: str,
) -> AsyncIterator[AsyncBackend]:
    """An empty backend of every store and side, and a near cache over memory."""
    if request.param == "near":
        created: EitherBackend = side.near()
    else:
        created = STORES[request.param](request, side)()
    if request.param in SERVED:
        # The tests of a process share its servers, and a cluster has one database: each test keeps its
        # keys under a prefix of its own, which still spreads them over the slots, and so over the nodes.
        created = side.prefixed(created, key_prefix)
    driven = _awaited(created) if isinstance(created, Backend) else created

    yield driven
    await driven.close()


@pytest.fixture(params=[*STORE_PARAMS, "near"])
async def unprefixed_backend(request: pytest.FixtureRequest, side: Side) -> AsyncIterator[AsyncBackend]:
    """An empty backend of every store, and a near cache over memory, with no prefix: delete_all is under test."""
    created: EitherBackend = side.near() if request.param == "near" else STORES[request.param](request, side)()
    driven = _awaited(created) if isinstance(created, Backend) else created

    yield driven
    await driven.close()


async def test_delete_all(unprefixed_backend: AsyncBackend, key_prefix: str) -> None:
    long = "x" * 300  # past what memcached takes in a key, which keeps its start readable
    keys = [f"{key_prefix}a", f"{key_prefix}*b", f"{key_prefix}__lock", f"{key_prefix}{long}", f"{key_prefix}__{long}"]
    await unprefixed_backend.set_many(dict.fromkeys(keys, b"1"))

    starred = await unprefixed_backend.delete_all(f"{key_prefix}*")
    spared = await unprefixed_backend.delete_all(key_prefix, but=f"{key_prefix}__")

    assert (starred, spared) == (1, 2)
    assert await unprefixed_backend.get_many(keys) == [None, None, b"1", None, b"1"]


def test_redis_needs_bytes() -> None:
    with pytest.raises(InvalidOptionsError):
        RedisBackend(Redis(decode_responses=True, socket_timeout=1))


def test_redis_needs_a_timeout() -> None:
    with pytest.raises(InvalidOptionsError, match="socket_timeout"):
        RedisBackend(Redis(socket_timeout=None))


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
@pytest.mark.skipif(sys.platform != "linux", reason="counts the open sockets of the process in /proc")
async def test_closing_a_backend_over_a_cluster_closes_its_sockets(
    side: Side,
    redis_cluster: Endpoint,
    key_prefix: str,
) -> None:
    before = open_sockets()
    backend = side.redis_cluster(redis_cluster)
    await call(backend.get, f"{key_prefix}k")

    await close(backend)

    # the sync RedisCluster of from_url leaves the sockets of its nodes open
    assert open_sockets() == before


async def test_get_set(backend: AsyncBackend) -> None:
    await backend.set("k", b"v")
    await backend.set("empty", b"")
    assert await backend.get("k") == b"v"
    assert await backend.get("empty") == b""
    assert await backend.get("missing") is None
    await backend.ping()


async def test_get_many(backend: AsyncBackend) -> None:
    await backend.set("a", b"1")
    await backend.set("c", b"3")
    assert await backend.get_many(["a", "b", "c"]) == [b"1", None, b"3"]
    assert await backend.get_many([]) == []


async def test_set_many(backend: AsyncBackend) -> None:
    await backend.set_many({"a": b"1", "b": b"2"}, ttl=3600)
    for key in ("a", "b"):
        left = await backend.ttl(key)
        assert left is not None
        assert 0 < left <= 3600


async def test_add(backend: AsyncBackend) -> None:
    assert await backend.add("k", b"1")
    assert not await backend.add("k", b"2")
    assert await backend.get("k") == b"1"


async def test_add_takes_its_own_value_again(backend: AsyncBackend) -> None:
    await backend.add("k", b"1", ttl=60)

    # a retry whose first answer was lost
    again = await backend.add("k", b"1", ttl=60)

    assert again
    assert await backend.get("k") == b"1"


async def test_set_replaces_ttl(backend: AsyncBackend) -> None:
    await backend.set("k", b"1", ttl=3600)
    await backend.set("k", b"2")
    assert await backend.ttl("k") == math.inf


async def test_delete(backend: AsyncBackend) -> None:
    await backend.set_many({"a": b"1", "b": b"1", "c": b"1"})
    assert await backend.delete("a")
    assert not await backend.delete("a")
    assert await backend.get_many(["a", "b", "c"]) == [None, b"1", b"1"]


async def test_incr(backend: AsyncBackend) -> None:
    assert await backend.incr("n", 5) == 5
    assert await backend.incr("n", -7) == -2
    assert await backend.get("n") == b"-2"
    await backend.set("m", b"40")
    assert await backend.incr("m", 2) == 42


async def test_incr_ttl_only_on_create(backend: AsyncBackend) -> None:
    await backend.incr("n", 1, ttl=60)
    await backend.incr("n", 1, ttl=3600)
    left = await backend.ttl("n")
    assert left is not None
    assert 0 < left <= 60
    await backend.incr("plain", 1)
    assert await backend.ttl("plain") == math.inf


async def test_incr_errors(backend: AsyncBackend) -> None:
    await backend.set("json", b'{"a":1}')
    with pytest.raises(EntryTypeError):
        await backend.incr("json", 1)
    await backend.set("padded", b"01")
    with pytest.raises(EntryTypeError):
        await backend.incr("padded", 1)


async def test_incr_past_the_largest_integer(
    backend: AsyncBackend,
    request: pytest.FixtureRequest,
) -> None:
    store: str = request.node.callspec.params["backend"]
    if store in ("redis", "cluster") and Feature.OVERFLOW_ERROR in request.getfixturevalue(f"{store}_server").lacks:
        pytest.skip("the server answers it as it does a value that is no integer")
    await backend.incr("max", _INT64_MAX)
    with pytest.raises(OverflowError):
        await backend.incr("max", 1)
    assert await backend.get("max") == str(_INT64_MAX).encode()


async def test_expire_and_ttl(backend: AsyncBackend) -> None:
    assert await backend.ttl("missing") is None
    await backend.set("k", b"1")
    assert await backend.ttl("k") == math.inf
    assert await backend.expire("k", 60)
    left = await backend.ttl("k")
    assert left is not None
    assert 0 < left <= 60
    assert not await backend.expire("missing", 60)


async def test_delete_many(backend: AsyncBackend) -> None:
    await backend.set_many({"a": b"1", "b": b"2", "kept": b"3"})

    removed = await backend.delete_many(["a", "b", "b", "missing"])

    assert removed == 2
    assert await backend.get_many(["a", "b", "kept"]) == [None, None, b"3"]
    assert await backend.delete_many([]) == 0


async def test_delete_if_equals(backend: AsyncBackend) -> None:
    assert await backend.add("lock", b"me", ttl=60)
    assert not await backend.delete_if_equals("lock", b"other")
    assert await backend.delete_if_equals("lock", b"me")
    assert await backend.get("lock") is None
    assert not await backend.delete_if_equals("lock", b"me")


async def test_expire_if_equals(backend: AsyncBackend) -> None:
    assert not await backend.expire_if_equals("lock", b"me", 3600)
    await backend.set("lock", b"me", ttl=60)
    assert not await backend.expire_if_equals("lock", b"other", 3600)
    left = await backend.ttl("lock")
    assert left is not None
    assert left <= 60
    assert await backend.expire_if_equals("lock", b"me", 3600)
    left = await backend.ttl("lock")
    assert left is not None
    assert 60 < left <= 3600


async def test_set_if_equals(backend: AsyncBackend) -> None:
    assert not await backend.set_if_equals("bucket", b"1", b"2", ttl=60)
    await backend.set("bucket", b"1", ttl=60)
    assert not await backend.set_if_equals("bucket", b"other", b"2", ttl=3600)
    assert await backend.get("bucket") == b"1"

    assert await backend.set_if_equals("bucket", b"1", b"2", ttl=3600)

    assert await backend.get("bucket") == b"2"
    left = await backend.ttl("bucket")
    assert left is not None
    assert 60 < left <= 3600


_KEYS = strategies.sampled_from(["a", "b", "c", "n"])
_VALUES = strategies.sampled_from([b"", b"x", b"1", b"-2", b"01", b'{"a":1}'])
_TTLS = strategies.sampled_from([None, 3600.0, 7200.0])  # long: the model never waits for real time
_BY = strategies.integers(-100, 100)
_INTEGER = re.compile(rb"0|-?[1-9][0-9]*")


async def test_a_backend_keeps_its_contract_in_any_order_of_calls(backend: AsyncBackend) -> None:  # noqa: C901 - one rule a method of the contract
    """Random runs of calls agree with a dict of a value and a TTL per key."""
    loop = asyncio.get_running_loop()

    def run[T](call: Awaitable[T]) -> T:
        return asyncio.run_coroutine_threadsafe(call, loop).result()  # type: ignore[arg-type]

    class Model(RuleBasedStateMachine):
        def __init__(self) -> None:
            super().__init__()

            run(backend.delete_many(["a", "b", "c", "n"]))
            self.entries: dict[str, tuple[bytes, float]] = {}

        @rule(key=_KEYS, value=_VALUES, ttl=_TTLS)
        def set(self, key: str, value: bytes, ttl: float | None) -> None:
            run(backend.set(key, value, ttl=ttl))

            self.entries[key] = (value, ttl or math.inf)

        @rule(values=strategies.dictionaries(_KEYS, _VALUES, max_size=3), ttl=_TTLS)
        def set_many(self, values: dict[str, bytes], ttl: float | None) -> None:
            run(backend.set_many(values, ttl=ttl))

            self.entries.update({key: (value, ttl or math.inf) for key, value in values.items()})

        @rule(key=_KEYS, value=_VALUES, ttl=_TTLS)
        def add(self, key: str, value: bytes, ttl: float | None) -> None:
            added = run(backend.add(key, value, ttl=ttl))

            held = self.entries.get(key)
            assert added == (held is None or held[0] == value)
            if added:
                self.entries[key] = (value, ttl or math.inf)

        @rule(key=_KEYS)
        def delete(self, key: str) -> None:
            assert run(backend.delete(key)) == (self.entries.pop(key, None) is not None)

        @rule(keys=strategies.lists(_KEYS, max_size=4))
        def delete_many(self, keys: list[str]) -> None:
            removed = run(backend.delete_many(keys))

            assert removed == sum(self.entries.pop(key, None) is not None for key in dict.fromkeys(keys))

        @rule(key=_KEYS, value=_VALUES)
        def delete_if_equals(self, key: str, value: bytes) -> None:
            equal = key in self.entries and self.entries[key][0] == value

            assert run(backend.delete_if_equals(key, value)) == equal
            if equal:
                del self.entries[key]

        @rule(key=_KEYS, value=_VALUES, ttl=_TTLS.filter(lambda ttl: ttl is not None))
        def expire_if_equals(self, key: str, value: bytes, ttl: float) -> None:
            equal = key in self.entries and self.entries[key][0] == value

            assert run(backend.expire_if_equals(key, value, ttl)) == equal
            if equal:
                self.entries[key] = (value, ttl)

        @rule(key=_KEYS, value=_VALUES, new_value=_VALUES, ttl=_TTLS)
        def set_if_equals(self, key: str, value: bytes, new_value: bytes, ttl: float | None) -> None:
            equal = key in self.entries and self.entries[key][0] == value

            assert run(backend.set_if_equals(key, value, new_value, ttl=ttl)) == equal
            if equal:
                self.entries[key] = (new_value, ttl or math.inf)

        @rule(key=_KEYS, by=_BY, ttl=_TTLS)
        def incr(self, key: str, by: int, ttl: float | None) -> None:
            held = self.entries.get(key)

            if held is not None and not _INTEGER.fullmatch(held[0]):
                with pytest.raises(EntryTypeError):
                    run(backend.incr(key, by, ttl=ttl))
                return
            total = (0 if held is None else int(held[0])) + by
            assert run(backend.incr(key, by, ttl=ttl)) == total
            self.entries[key] = (str(total).encode(), (ttl or math.inf) if held is None else held[1])

        @rule(key=_KEYS, ttl=_TTLS.filter(lambda ttl: ttl is not None))
        def expire(self, key: str, ttl: float) -> None:
            assert run(backend.expire(key, ttl)) == (key in self.entries)
            if key in self.entries:
                self.entries[key] = (self.entries[key][0], ttl)

        @invariant()
        def reads_agree(self) -> None:
            keys = ["a", "b", "c", "n"]

            values = run(backend.get_many(keys))
            left = [run(backend.ttl(key)) for key in keys]

            assert values == [self.entries.get(key, (None,))[0] for key in keys]
            for key, seconds in zip(keys, left, strict=True):
                if key not in self.entries:
                    assert seconds is None
                elif self.entries[key][1] == math.inf:
                    assert seconds == math.inf
                else:
                    assert seconds is not None
                    assert 0 < seconds <= self.entries[key][1]

    # each step is a call to a server: few runs, and a short one each, keep the test in seconds
    checks = settings(max_examples=15, stateful_step_count=20, deadline=None)
    await asyncio.to_thread(run_state_machine_as_test, Model, settings=checks)


class _AwaitSync:
    """Drives a sync backend through these async tests: every method becomes a coroutine."""

    __slots__ = ("_backend",)

    def __init__(self, backend: Backend) -> None:
        self._backend = backend

    def __getattr__(self, name: str) -> Callable[..., object]:
        method = getattr(self._backend, name)

        async def call(*args: object, **kwargs: object) -> object:
            return method(*args, **kwargs)

        return call


def _awaited(backend: Backend) -> AsyncBackend:
    """Drive backend, of the sync side, through these async tests."""
    return _AwaitSync(backend)  # type: ignore[return-value]  # every method of AsyncBackend, made of the sync one
