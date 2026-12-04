"""What the Postgres backend and bus of asyncpg, which is async alone, do past the contract, and every library at once."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import random
from typing import TYPE_CHECKING, Any

import asyncpg  # type: ignore[import-untyped]  # it has no types
import psycopg
import psycopg_pool
import pytest

from pashe import AsyncCache
from pashe._internal.chance import RANDOM
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend, MemoryBackend, NearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib import asyncpg as with_asyncpg
from pashe.contrib import psycopg as with_psycopg
from pashe.errors import BackendError, CircuitOpenError, EntryTooLargeError
from tests.harness.helpers import await_subscribed, call, wait_subscribed
from tests.harness.postgres import LazyAsyncConnectionPool, lazy_pool
from tests.integration.backends.test_postgres_async import is_not_subscribed, is_subscribed, reads, until

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterator

pytestmark = pytest.mark.postgres

_LIBRARIES = ["psycopg", "psycopg-async", "asyncpg"]


@pytest.fixture
async def pool(postgres_table: str) -> AsyncIterator[Any]:
    """A pool of asyncpg of its own over the Postgres of the test process."""
    opened = await asyncpg.create_pool(postgres_table, min_size=1, max_size=8)
    yield opened
    # what a bus is subscribed with has no one to wait for
    opened.terminate()


@pytest.fixture
async def library(request: pytest.FixtureRequest, postgres_table: str) -> AsyncIterator[_Library]:
    """A library of Postgres, with a pool of its own over the Postgres of the test process."""
    made = _Library(request.param, postgres_table)
    yield made
    await made.close()


class _Library:
    def __init__(self, name: str, url: str) -> None:
        self.name = name
        self.module: Any = with_asyncpg if name == "asyncpg" else with_psycopg
        self.pool: Any
        match name:
            case "asyncpg":
                self.pool = lazy_pool(url)
            case "psycopg-async":
                self.pool = LazyAsyncConnectionPool(url, min_size=1, max_size=8, open=False, timeout=5)
            case _:
                self.pool = psycopg_pool.ConnectionPool(url, min_size=1, max_size=8, open=True, timeout=5)

    def backend(self, **options: Any) -> Any:
        name = {"psycopg": "PsycopgBackend", "psycopg-async": "AsyncPsycopgBackend"}.get(self.name, "AsyncpgBackend")
        return getattr(self.module, name)(self.pool, **options)

    def bus(self, **options: Any) -> Any:
        name = {"psycopg": "PsycopgBus", "psycopg-async": "AsyncPsycopgBus"}.get(self.name, "AsyncpgBus")
        return getattr(self.module, name)(self.pool, **options)

    async def open(self) -> None:
        if self.name != "psycopg":
            await (self.pool if self.name == "asyncpg" else self.pool.open())

    async def close(self) -> None:
        if self.name == "asyncpg":
            # what a bus is subscribed with has no one to wait for
            self.pool.terminate()
        else:
            await call(self.pool.close)


async def test_every_library_shares_the_table(postgres_table: str, key_prefix: str) -> None:
    async with _each(postgres_table) as backends:
        for index, backend in enumerate(backends):
            await call(backend.set, f"{key_prefix}{index}", bytes([index]), ttl=60)

        read = [await call(backend.get_many, [f"{key_prefix}{i}" for i in range(3)]) for backend in backends]

    assert read == [[b"\0", b"\1", b"\2"]] * 3


async def test_a_key_may_have_a_nul_and_any_letter(pool: Any, key_prefix: str) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool)
    key = f"{key_prefix}\0%_'ключ"

    await backend.set(key, b"1", ttl=60)

    assert await backend.get(key) == b"1"


async def test_an_expired_entry_is_a_miss_and_is_deleted(
    pool: Any,
    key_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool, table="expired_asyncpg")
    await backend.create_table()
    # no write cleans up on its own here: delete_expired finds every expired entry
    monkeypatch.setattr("pashe._internal.backends.postgres.backend_async._DELETE_EXPIRED_CHANCE", 0)
    await backend.set_many({f"{key_prefix}{i}": b"1" for i in range(2500)}, ttl=0.001)
    await backend.set(f"{key_prefix}live", b"1", ttl=60)
    await asyncio.sleep(0.05)

    missing = await backend.get(f"{key_prefix}0")
    existed = await backend.delete(f"{key_prefix}0")
    deleted = await backend.delete_expired()

    assert (missing, existed, deleted) == (None, False, 2499)
    assert await backend.get(f"{key_prefix}live") == b"1"


async def test_a_write_deletes_some_expired_entries(
    pool: Any,
    key_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool, table="cleanup_asyncpg")
    await backend.create_table()
    await backend.set(f"{key_prefix}old", b"1", ttl=0.001)
    await asyncio.sleep(0.05)
    monkeypatch.setattr(RANDOM, "random", lambda: 0.0)

    await backend.set(f"{key_prefix}new", b"1", ttl=60)

    monkeypatch.undo()
    assert await backend.delete_expired() == 0


async def test_a_write_of_a_thousand_rows_always_cleans_up(pool: Any, key_prefix: str) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool, table="cleanup_many_asyncpg")
    await backend.create_table()
    await backend.set(f"{key_prefix}old", b"1", ttl=0.001)
    await asyncio.sleep(0.05)

    await backend.set_many({f"{key_prefix}{number}": b"1" for number in range(1000)}, ttl=60)

    assert await backend.delete_expired() == 0


async def test_an_expired_key_is_free_for_add_and_incr(pool: Any, key_prefix: str) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool)
    await backend.set_many({f"{key_prefix}a": b"old", f"{key_prefix}n": b"41"}, ttl=0.001)
    await asyncio.sleep(0.05)

    added = await backend.add(f"{key_prefix}a", b"new", ttl=60)
    count = await backend.incr(f"{key_prefix}n", 1, ttl=60)

    assert (added, count) == (True, 1)


async def test_an_expired_entry_is_neither_expired_nor_deleted_again(pool: Any, key_prefix: str) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool)
    key = f"{key_prefix}k"
    await backend.set(key, b"1", ttl=0.001)
    await asyncio.sleep(0.05)

    assert await backend.ttl(key) is None
    assert not await backend.expire(key, 60)
    assert not await backend.expire_if_equals(key, b"1", 60)
    assert not await backend.delete_if_equals(key, b"1")


@pytest.mark.parametrize(
    "library",
    [pytest.param("psycopg-async", id="psycopg"), pytest.param("asyncpg", id="asyncpg")],
    indirect=True,
)
async def test_the_table_is_made_once_however_many_processes_ask(library: _Library) -> None:
    await library.open()
    backend = library.backend(table=f"made_{library.name.replace('-', '_')}")

    await asyncio.gather(*(backend.create_table() for _ in range(6)))

    assert await backend.get("missing") is None


async def test_a_table_not_made_yet_says_how_to_make_it(pool: Any) -> None:
    with pytest.raises(asyncpg.UndefinedTableError) as raised:
        await with_asyncpg.AsyncpgBackend(pool, table="nowhere").get("k")

    assert raised.value.__notes__ == [
        "pashe: create it with create_table of the backend, when the application starts or in a migration"
    ]


async def test_a_key_past_what_an_index_takes_is_too_large(pool: Any) -> None:
    key = random.Random(1).randbytes(4500).hex()  # noqa: S311 - no secret: what compression does not shorten

    with pytest.raises(EntryTooLargeError):
        await with_asyncpg.AsyncpgBackend(pool).set(key, b"1", ttl=60)
    assert await with_asyncpg.AsyncpgBackend(pool).get(key) is None


async def test_the_backend_leaves_the_pool_open(pool: Any, key_prefix: str) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool)
    await backend.close()

    await backend.set(f"{key_prefix}k", b"1", ttl=60)

    assert await backend.get(f"{key_prefix}k") == b"1"


async def test_a_postgres_that_is_down_is_an_outage_and_opens_the_breaker() -> None:
    pool = lazy_pool("postgresql://postgres@127.0.0.1:1/postgres")
    backend = with_asyncpg.AsyncpgBackend(pool, breaker=CircuitBreaker(max_failures=1))

    with pytest.raises(BackendError):
        await backend.get("k")
    with pytest.raises(CircuitOpenError):
        await backend.get("k")
    pool.terminate()


async def test_a_query_past_its_timeout_is_an_outage(postgres_table: str) -> None:
    with psycopg_pool.ConnectionPool(postgres_table, min_size=1, kwargs={"options": "-c statement_timeout=50"}) as pool:
        backend = with_psycopg.PsycopgBackend(pool)
        with pytest.raises(BackendError, match="statement timeout"):
            backend._fetch("SELECT pg_sleep(5)")  # noqa: SLF001
    pool_async = asyncpg.create_pool(postgres_table, min_size=1, command_timeout=0.05)
    async with pool_async:
        with pytest.raises(BackendError):
            await with_asyncpg.AsyncpgBackend(pool_async)._fetch("SELECT pg_sleep(5)")  # noqa: SLF001


async def test_a_call_that_gets_no_connection_of_a_busy_asyncpg_pool_is_an_outage(postgres_table: str) -> None:
    async with asyncpg.create_pool(postgres_table, min_size=1, max_size=1) as pool, pool.acquire():
        with pytest.raises(BackendError):
            await with_asyncpg.AsyncpgBackend(pool, timeout=0.05).get("k")
        bus = with_asyncpg.AsyncpgBus(pool, timeout=0.05)
        with pytest.raises(BackendError):
            await bus.publish(["k"])
        with pytest.raises(BackendError):
            await anext(bus.subscribe())


async def test_a_bug_is_no_outage(pool: Any) -> None:
    with pytest.raises(asyncpg.PostgresSyntaxError):
        await with_asyncpg.AsyncpgBackend(pool)._fetch("SELECT FROM WHERE")  # noqa: SLF001


async def test_a_pool_nobody_awaited_is_a_bug(postgres_table: str) -> None:
    pool = asyncpg.create_pool(postgres_table, min_size=1)

    with pytest.raises(asyncpg.InterfaceError, match="not initialized"):
        await with_asyncpg.AsyncpgBackend(pool).get("k")


async def test_a_table_may_be_in_a_schema(pool: Any) -> None:
    backend = with_asyncpg.AsyncpgBackend(pool, table="public.in_a_schema")

    await backend.create_table()
    await backend.set("k", b"1", ttl=60)

    assert await backend.get("k") == b"1"


async def test_a_bus_drops_the_copies_of_every_library(postgres_table: str, key_prefix: str) -> None:
    channel = f"ch_{key_prefix.rstrip(':')}"
    key = f"{key_prefix}k"
    async with _near_caches(postgres_table, channel) as nears:
        for writer in nears:
            await call(writer.set, key, b"before", ttl=60)
            for near in nears:
                await until(functools.partial(_reads_either, near, key, b"before"))

            await call(writer.set, key, b"after", ttl=60)

            for near in nears:
                await until(functools.partial(_reads_either, near, key, b"after"))


async def test_a_bus_hears_more_keys_than_a_notification_takes(pool: Any, key_prefix: str) -> None:
    bus = with_asyncpg.AsyncpgBus(pool, channel=f"many_{key_prefix.rstrip(':')}")
    keys = [f"{key_prefix}{index}" for index in range(1000)]
    heard: list[str] = []

    async with contextlib.aclosing(bus.subscribe()) as stream:
        assert await anext(stream) is None
        await bus.publish(keys)
        while len(heard) < len(keys):
            message: list[str] | None = await asyncio.wait_for(anext(stream), 10)
            heard.extend(message or [])

    assert sorted(heard) == sorted(keys)


async def test_a_bus_over_a_connection_that_is_lost_drops_every_copy_and_subscribes_again(
    pool: Any,
    postgres_table: str,
    key_prefix: str,
) -> None:
    channel = f"lost_{key_prefix.rstrip(':')}"
    bus = with_asyncpg.AsyncpgBus(pool, channel=channel)
    near = AsyncNearCacheBackend(AsyncMemoryBackend(), with_asyncpg.AsyncpgBackend(pool), local_ttl=600, bus=bus)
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


async def test_a_bus_that_stops_gives_its_connection_back(pool: Any, postgres_table: str, key_prefix: str) -> None:
    channel = f"stop_{key_prefix.rstrip(':')}"
    async with contextlib.aclosing(with_asyncpg.AsyncpgBus(pool, channel=channel).subscribe()) as stream:
        assert await anext(stream) is None

    await until(lambda: is_not_subscribed(postgres_table, channel))
    assert await with_asyncpg.AsyncpgBackend(pool).get("missing") is None


async def test_a_bus_over_a_postgres_that_is_down_lets_the_cache_answer() -> None:
    pool = LazyAsyncConnectionPool("postgresql://postgres@127.0.0.1:1/postgres", open=False, timeout=0.2)
    near = AsyncNearCacheBackend(
        AsyncMemoryBackend(),
        with_psycopg.AsyncPsycopgBackend(pool),
        bus=with_psycopg.AsyncPsycopgBus(pool),
    )
    cache = AsyncCache(near)

    @cache(ttl=60, key="k")
    async def load() -> int:
        return 1

    assert await load() == 1
    await cache.close()
    await pool.close()


async def _reads_either(near: Any, key: str, value: bytes) -> bool:
    return bool(await call(near.get, key) == value)


@contextlib.asynccontextmanager
async def _each(url: str) -> AsyncGenerator[list[Any]]:
    libraries = [_Library(name, url) for name in _LIBRARIES]
    for library in libraries:
        await library.open()
    yield [library.backend() for library in libraries]
    for library in libraries:
        await library.close()


@contextlib.asynccontextmanager
async def _near_caches(url: str, channel: str) -> AsyncGenerator[list[Any]]:
    libraries = [_Library(name, url) for name in _LIBRARIES]
    nears: list[Any] = []
    for library in libraries:
        await library.open()
        backend, bus = library.backend(), library.bus(channel=channel)
        if library.name == "psycopg":
            nears.append(NearCacheBackend(MemoryBackend(), backend, local_ttl=600, bus=bus))
        else:
            nears.append(AsyncNearCacheBackend(AsyncMemoryBackend(), backend, local_ttl=600, bus=bus))
    # a near cache subscribes with its first copy
    await call(nears[0].set, channel, b"warm", ttl=60)
    for near in nears:
        await call(near.get, channel)
    await until(lambda: is_subscribed(url, channel, subscribers=len(nears)))
    # subscribed as the near caches see it: only then a read keeps a copy, which the bus alone can drop
    for near in nears:
        await (
            await_subscribed(near)
            if isinstance(near, AsyncNearCacheBackend)
            else asyncio.to_thread(wait_subscribed, near)
        )
    yield nears
    for library, near in zip(libraries, nears, strict=True):
        await call(near.close)
        await library.close()
