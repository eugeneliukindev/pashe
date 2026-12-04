"""What the Postgres backend and bus of psycopg do past the contract.

asyncpg, which is async alone, and the tests of every library at once are in test_postgres_asyncio.py.
"""

from __future__ import annotations

import asyncio
import contextlib
import random
import time
from typing import TYPE_CHECKING, Any

import psycopg
import psycopg_pool
import pytest

from pashe._internal.chance import RANDOM
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib.psycopg import AsyncPsycopgBackend, AsyncPsycopgBus
from pashe.errors import BackendError, CircuitOpenError, EntryTooLargeError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

pytestmark = pytest.mark.postgres


@pytest.fixture
async def pool(postgres_table: str) -> AsyncIterator[psycopg_pool.AsyncConnectionPool[Any]]:
    """A pool of its own over the Postgres of the test process."""
    async with psycopg_pool.AsyncConnectionPool(postgres_table, min_size=1, max_size=8, timeout=5) as opened:
        yield opened


async def test_a_key_may_have_a_nul_and_any_letter(
    pool: psycopg_pool.AsyncConnectionPool[Any], key_prefix: str
) -> None:
    backend = AsyncPsycopgBackend(pool)
    key = f"{key_prefix}\0%_'ключ"

    await backend.set(key, b"1", ttl=60)

    assert await backend.get(key) == b"1"


async def test_an_expired_entry_is_a_miss_and_is_deleted(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    key_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend = AsyncPsycopgBackend(pool, table="expired_psycopg")
    await backend.create_table()
    # no write cleans up on its own here: delete_expired finds every expired entry
    for module in ("backend_async", "backend_sync"):
        monkeypatch.setattr(f"pashe._internal.backends.postgres.{module}._DELETE_EXPIRED_CHANCE", 0)
    await backend.set_many({f"{key_prefix}{i}": b"1" for i in range(2500)}, ttl=0.001)
    await backend.set(f"{key_prefix}live", b"1", ttl=60)
    await asyncio.sleep(0.05)

    missing = await backend.get(f"{key_prefix}0")
    existed = await backend.delete(f"{key_prefix}0")
    deleted = await backend.delete_expired()

    assert (missing, existed, deleted) == (None, False, 2499)
    assert await backend.get(f"{key_prefix}live") == b"1"


async def test_a_write_deletes_some_expired_entries(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    key_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend = AsyncPsycopgBackend(pool, table="cleanup_psycopg")
    await backend.create_table()
    await backend.set(f"{key_prefix}old", b"1", ttl=0.001)
    await asyncio.sleep(0.05)
    monkeypatch.setattr(RANDOM, "random", lambda: 0.0)

    await backend.set(f"{key_prefix}new", b"1", ttl=60)

    monkeypatch.undo()
    assert await backend.delete_expired() == 0


async def test_a_write_of_a_thousand_rows_always_cleans_up(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    key_prefix: str,
) -> None:
    backend = AsyncPsycopgBackend(pool, table="cleanup_many_psycopg")
    await backend.create_table()
    await backend.set(f"{key_prefix}old", b"1", ttl=0.001)
    await asyncio.sleep(0.05)

    await backend.set_many({f"{key_prefix}{number}": b"1" for number in range(1000)}, ttl=60)

    assert await backend.delete_expired() == 0


async def test_an_expired_key_is_free_for_add_and_incr(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    key_prefix: str,
) -> None:
    backend = AsyncPsycopgBackend(pool)
    await backend.set_many({f"{key_prefix}a": b"old", f"{key_prefix}n": b"41"}, ttl=0.001)
    await asyncio.sleep(0.05)

    added = await backend.add(f"{key_prefix}a", b"new", ttl=60)
    count = await backend.incr(f"{key_prefix}n", 1, ttl=60)

    assert (added, count) == (True, 1)


async def test_an_expired_entry_is_neither_expired_nor_deleted_again(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    key_prefix: str,
) -> None:
    backend = AsyncPsycopgBackend(pool)
    key = f"{key_prefix}k"
    await backend.set(key, b"1", ttl=0.001)
    await asyncio.sleep(0.05)

    assert await backend.ttl(key) is None
    assert not await backend.expire(key, 60)
    assert not await backend.expire_if_equals(key, b"1", 60)
    assert not await backend.delete_if_equals(key, b"1")


async def test_a_table_not_made_yet_says_how_to_make_it(pool: psycopg_pool.AsyncConnectionPool[Any]) -> None:
    with pytest.raises(psycopg.errors.UndefinedTable) as raised:
        await AsyncPsycopgBackend(pool, table="nowhere").get("k")

    assert raised.value.__notes__ == [
        "pashe: create it with create_table of the backend, when the application starts or in a migration"
    ]


async def test_a_key_past_what_an_index_takes_is_too_large(pool: psycopg_pool.AsyncConnectionPool[Any]) -> None:
    key = random.Random(1).randbytes(4500).hex()  # noqa: S311 - no secret: what compression does not shorten

    with pytest.raises(EntryTooLargeError):
        await AsyncPsycopgBackend(pool).set(key, b"1", ttl=60)
    assert await AsyncPsycopgBackend(pool).get(key) is None


async def test_the_backend_leaves_the_pool_open(pool: psycopg_pool.AsyncConnectionPool[Any], key_prefix: str) -> None:
    backend = AsyncPsycopgBackend(pool)
    await backend.close()

    await backend.set(f"{key_prefix}k", b"1", ttl=60)

    assert await backend.get(f"{key_prefix}k") == b"1"


async def test_a_postgres_that_is_down_is_an_outage_and_opens_the_breaker() -> None:
    url = "postgresql://postgres@127.0.0.1:1/postgres"
    async with psycopg_pool.AsyncConnectionPool(url, min_size=0, max_size=4, timeout=0.2) as pool:
        backend = AsyncPsycopgBackend(pool, breaker=CircuitBreaker(max_failures=1))

        with pytest.raises(BackendError):
            await backend.get("k")
        with pytest.raises(CircuitOpenError):
            await backend.get("k")


async def test_a_bug_is_no_outage(pool: psycopg_pool.AsyncConnectionPool[Any]) -> None:
    with pytest.raises(psycopg.errors.SyntaxError):
        await AsyncPsycopgBackend(pool)._fetch("SELECT FROM WHERE")  # noqa: SLF001


async def test_a_table_may_be_in_a_schema(pool: psycopg_pool.AsyncConnectionPool[Any]) -> None:
    backend = AsyncPsycopgBackend(pool, table="public.in_a_schema")

    await backend.create_table()
    await backend.set("k", b"1", ttl=60)

    assert await backend.get("k") == b"1"


async def test_a_bus_hears_more_keys_than_a_notification_takes(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    key_prefix: str,
) -> None:
    bus = AsyncPsycopgBus(pool, channel=f"many_{key_prefix.rstrip(':')}")
    keys = [f"{key_prefix}{index}" for index in range(1000)]
    heard: list[str] = []

    async with contextlib.aclosing(bus.subscribe()) as stream:
        assert await anext(stream) is None
        await bus.publish(keys)
        deadline = time.monotonic() + 10
        while len(heard) < len(keys):
            assert time.monotonic() < deadline
            message: list[str] | None = await anext(stream)
            heard.extend(message or [])

    assert sorted(heard) == sorted(keys)


async def test_a_bus_over_a_connection_that_is_lost_drops_every_copy_and_subscribes_again(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    postgres_table: str,
    key_prefix: str,
) -> None:
    channel = f"lost_{key_prefix.rstrip(':')}"
    bus = AsyncPsycopgBus(pool, channel=channel)
    near = AsyncNearCacheBackend(AsyncMemoryBackend(), AsyncPsycopgBackend(pool), local_ttl=600, bus=bus)
    key = f"{key_prefix}k"
    await near.set(key, b"before", ttl=60)
    # a near cache subscribes with its first copy
    assert await reads(near, key, b"before")
    await until(lambda: is_subscribed(postgres_table, channel))

    async with await psycopg.AsyncConnection.connect(postgres_table, autocommit=True) as other:
        await other.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE %s AND pid <> pg_backend_pid()",
            (f"%{channel}%",),
        )
        await other.execute("UPDATE pashe_cache SET value = %s WHERE key = %s", (b"after", key.encode()))

    await until(lambda: reads(near, key, b"after"))
    await until(lambda: is_subscribed(postgres_table, channel))
    await near.close()


async def test_a_bus_that_stops_gives_its_connection_back(
    pool: psycopg_pool.AsyncConnectionPool[Any],
    postgres_table: str,
    key_prefix: str,
) -> None:
    channel = f"stop_{key_prefix.rstrip(':')}"
    async with contextlib.aclosing(AsyncPsycopgBus(pool, channel=channel).subscribe()) as stream:
        assert await anext(stream) is None

    await until(lambda: is_not_subscribed(postgres_table, channel))
    assert await AsyncPsycopgBackend(pool).get("missing") is None


# Any: holds returns a bool on the sync side and an awaitable of it on the async one
async def until(holds: Callable[[], Any]) -> None:
    """Wait up to 10 seconds for holds to hold."""
    deadline = time.monotonic() + 10
    while not await holds():
        assert time.monotonic() < deadline
        await asyncio.sleep(0.02)


async def reads(near: AsyncNearCacheBackend, key: str, value: bytes) -> bool:
    """Whether near reads value at key."""
    return await near.get(key) == value


async def is_subscribed(url: str, channel: str, *, subscribers: int = 1) -> bool:
    """Whether at least subscribers connections of the Postgres at url listen on channel."""
    async with await psycopg.AsyncConnection.connect(url) as connection:
        cursor = await connection.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE query ILIKE %s", (f'listen "{channel}"%',)
        )
        row = await cursor.fetchone()
    assert row is not None
    return bool(row[0] >= subscribers)


async def is_not_subscribed(url: str, channel: str) -> bool:
    """Whether no connection of the Postgres at url listens on channel."""
    return not await is_subscribed(url, channel)
