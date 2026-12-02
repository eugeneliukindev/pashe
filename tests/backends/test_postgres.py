"""What the Postgres backends and buses do past the contract, through each library and on each side."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import inspect
import random
import threading
import time
from typing import TYPE_CHECKING, Any

import asyncpg  # type: ignore[import-untyped]  # it has no types
import psycopg
import psycopg_pool
import pytest
from psycopg.rows import dict_row

from pashe import AsyncCache
from pashe._internal.backends.postgres.errors import translated
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend, MemoryBackend, NearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.buses import Invalidation
from pashe.contrib import asyncpg as with_asyncpg
from pashe.contrib import psycopg as with_psycopg
from pashe.errors import BackendError, CircuitOpenError, EntryTooLargeError, InvalidOptionsError
from tests.harness.helpers import await_subscribed, call, wait_subscribed
from tests.harness.postgres import LazyAsyncConnectionPool, lazy_pool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

pytestmark = pytest.mark.postgres

_LIBRARIES = ["psycopg", "psycopg-async", "asyncpg"]


@pytest.fixture(params=_LIBRARIES)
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


async def test_a_key_may_have_a_nul_and_any_letter(library: _Library, key_prefix: str) -> None:
    backend = library.backend()
    key = f"{key_prefix}\0%_'ключ"

    await call(backend.set, key, b"1", ttl=60)

    assert await call(backend.get, key) == b"1"


async def test_an_expired_entry_is_a_miss_and_is_deleted(
    library: _Library,
    key_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = f"expired_{library.name.replace('-', '_')}"
    backend = library.backend(table=table)
    await call(backend.create_table)
    # no write cleans up on its own here: delete_expired finds every expired entry
    for module in ("backend_async", "backend_sync"):
        monkeypatch.setattr(f"pashe._internal.backends.postgres.{module}._DELETE_EXPIRED_CHANCE", 0)
    await call(backend.set_many, {f"{key_prefix}{i}": b"1" for i in range(2500)}, ttl=0.001)
    await call(backend.set, f"{key_prefix}live", b"1", ttl=60)
    await asyncio.sleep(0.05)

    missing = await call(backend.get, f"{key_prefix}0")
    existed = await call(backend.delete, f"{key_prefix}0")
    deleted = await call(backend.delete_expired)

    assert (missing, existed, deleted) == (None, False, 2499)
    assert await call(backend.get, f"{key_prefix}live") == b"1"


async def test_a_write_deletes_some_expired_entries(
    library: _Library,
    key_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = f"cleanup_{library.name.replace('-', '_')}"
    backend = library.backend(table=table)
    await call(backend.create_table)
    await call(backend.set, f"{key_prefix}old", b"1", ttl=0.001)
    await asyncio.sleep(0.05)
    monkeypatch.setattr("random.random", lambda: 0.0)

    await call(backend.set, f"{key_prefix}new", b"1", ttl=60)

    monkeypatch.undo()
    assert await call(backend.delete_expired) == 0


async def test_a_write_of_a_thousand_rows_always_cleans_up(library: _Library, key_prefix: str) -> None:
    table = f"cleanup_many_{library.name.replace('-', '_')}"
    backend = library.backend(table=table)
    await call(backend.create_table)
    await call(backend.set, f"{key_prefix}old", b"1", ttl=0.001)
    await asyncio.sleep(0.05)

    await call(backend.set_many, {f"{key_prefix}{number}": b"1" for number in range(1000)}, ttl=60)

    assert await call(backend.delete_expired) == 0


async def test_an_expired_key_is_free_for_add_and_incr(library: _Library, key_prefix: str) -> None:
    backend = library.backend()
    await call(backend.set_many, {f"{key_prefix}a": b"old", f"{key_prefix}n": b"41"}, ttl=0.001)
    await asyncio.sleep(0.05)

    added = await call(backend.add, f"{key_prefix}a", b"new", ttl=60)
    count = await call(backend.incr, f"{key_prefix}n", 1, ttl=60)

    assert (added, count) == (True, 1)


async def test_an_expired_entry_is_neither_expired_nor_deleted_again(library: _Library, key_prefix: str) -> None:
    backend = library.backend()
    key = f"{key_prefix}k"
    await call(backend.set, key, b"1", ttl=0.001)
    await asyncio.sleep(0.05)

    assert await call(backend.ttl, key) is None
    assert not await call(backend.expire, key, 60)
    assert not await call(backend.expire_if_equals, key, b"1", 60)
    assert not await call(backend.delete_if_equals, key, b"1")


async def test_the_table_is_made_once_however_many_processes_ask(library: _Library) -> None:
    await library.open()
    backend = library.backend(table=f"made_{library.name.replace('-', '_')}")

    if library.name == "psycopg":
        threads = [threading.Thread(target=backend.create_table) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    else:
        await asyncio.gather(*(backend.create_table() for _ in range(6)))

    assert await call(backend.get, "missing") is None


async def test_a_table_not_made_yet_says_how_to_make_it(library: _Library) -> None:
    with pytest.raises((psycopg.errors.UndefinedTable, asyncpg.UndefinedTableError)) as raised:
        await call(library.backend(table="nowhere").get, "k")

    assert raised.value.__notes__ == [
        "pashe: create it with create_table of the backend, when the application starts or in a migration"
    ]


async def test_a_key_past_what_an_index_takes_is_too_large(library: _Library) -> None:
    key = random.Random(1).randbytes(4500).hex()  # noqa: S311 - no secret: what compression does not shorten

    with pytest.raises(EntryTooLargeError):
        await call(library.backend().set, key, b"1", ttl=60)
    assert await call(library.backend().get, key) is None


async def test_the_backend_leaves_the_pool_open(library: _Library, key_prefix: str) -> None:
    backend = library.backend()
    await call(getattr(backend, "close" if library.name == "psycopg" else "aclose"))

    await call(backend.set, f"{key_prefix}k", b"1", ttl=60)

    assert await call(backend.get, f"{key_prefix}k") == b"1"


async def test_rows_and_bytes_do_not_depend_on_the_settings_of_the_pool(postgres_table: str, key_prefix: str) -> None:
    options = {"row_factory": dict_row}
    with psycopg_pool.ConnectionPool(postgres_table, min_size=1, kwargs=options) as pool:
        backend = with_psycopg.PsycopgBackend(pool)

        backend.set(f"{key_prefix}k", b"1", ttl=60)

        assert backend.get(f"{key_prefix}k") == b"1"
        assert backend.incr(f"{key_prefix}n", 5) == 5


@pytest.mark.parametrize("name", _LIBRARIES)
async def test_a_postgres_that_is_down_is_an_outage_and_opens_the_breaker(name: str) -> None:
    url = "postgresql://postgres@127.0.0.1:1/postgres"
    library = _Library.__new__(_Library)
    library.name = name
    library.module = with_asyncpg if name == "asyncpg" else with_psycopg
    match name:
        case "asyncpg":
            library.pool = lazy_pool(url)
        case "psycopg-async":
            library.pool = LazyAsyncConnectionPool(url, min_size=0, max_size=4, open=False, timeout=0.2)
        case _:
            library.pool = psycopg_pool.ConnectionPool(url, min_size=0, max_size=4, open=True, timeout=0.2)
    backend = library.backend(breaker=CircuitBreaker(max_failures=1))

    with pytest.raises(BackendError):
        await call(backend.get, "k")
    with pytest.raises(CircuitOpenError):
        await call(backend.get, "k")
    await library.close()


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


async def test_a_bug_is_no_outage(library: _Library) -> None:
    await library.open()
    with pytest.raises((psycopg.errors.SyntaxError, asyncpg.PostgresSyntaxError)):
        await call(library.backend()._fetch, "SELECT FROM WHERE")  # noqa: SLF001


async def test_a_pool_nobody_awaited_is_a_bug(postgres_table: str) -> None:
    pool = asyncpg.create_pool(postgres_table, min_size=1)

    with pytest.raises(asyncpg.InterfaceError, match="not initialized"):
        await with_asyncpg.AsyncpgBackend(pool).get("k")


@pytest.mark.parametrize("sqlstate", ["08006", "40P01", "53300", "55P03", "57014", "57P01", "58030", "25006", None])
def test_what_a_later_call_may_get_past_is_an_outage(sqlstate: str | None) -> None:
    assert isinstance(translated(Exception("down"), sqlstate), BackendError)


@pytest.mark.parametrize("sqlstate", ["42601", "42501", "28P01", "22P02", "XX000"])
def test_what_no_wait_fixes_goes_up_as_it_is(sqlstate: str) -> None:
    assert translated(Exception("refused"), sqlstate) is None


@pytest.mark.parametrize("table", ["", "Cache", "a-b", "a.b.c", "a;drop", 'a"b', "1a", "a ", "ё"])
def test_a_table_that_needs_quotes_is_refused(table: str) -> None:
    pool = psycopg_pool.ConnectionPool("", open=False)

    with pytest.raises(InvalidOptionsError, match="table is"):
        with_psycopg.PsycopgBackend(pool, table=table)


async def test_a_table_may_be_in_a_schema(library: _Library) -> None:
    await library.open()
    backend = library.backend(table="public.in_a_schema")

    await call(backend.create_table)
    await call(backend.set, "k", b"1", ttl=60)

    assert await call(backend.get, "k") == b"1"


@pytest.mark.parametrize("channel", ["", "x" * 64])
def test_a_channel_postgres_would_cut_is_refused(channel: str) -> None:
    pool = psycopg_pool.ConnectionPool("", open=False)

    with pytest.raises(InvalidOptionsError, match="channel is"):
        with_psycopg.PsycopgBus(pool, channel=channel)


@pytest.mark.parametrize(
    "made",
    [
        with_psycopg.PsycopgBackend,
        with_psycopg.PsycopgBus,
        with_psycopg.AsyncPsycopgBackend,
        with_psycopg.AsyncPsycopgBus,
    ],
    ids=lambda made: f"{made.__module__.rpartition('.')[2]}.{made.__name__}",
)
def test_another_thing_than_a_pool_is_refused(made: Any) -> None:
    with pytest.raises(TypeError, match="pool must be"):
        made("postgresql://localhost")


async def test_a_bus_drops_the_copies_of_every_library(postgres_table: str, key_prefix: str) -> None:
    channel = f"ch_{key_prefix.rstrip(':')}"
    key = f"{key_prefix}k"
    async with _near_caches(postgres_table, channel) as nears:
        for writer in nears:
            await call(writer.set, key, b"before", ttl=60)
            for near in nears:
                await _until(functools.partial(_reads, near, key, b"before"))

            await call(writer.set, key, b"after", ttl=60)

            for near in nears:
                await _until(functools.partial(_reads, near, key, b"after"))


def test_the_buses_of_every_library_share_a_channel_by_default() -> None:
    buses = [with_psycopg.PsycopgBus, with_psycopg.AsyncPsycopgBus, with_asyncpg.AsyncpgBus]

    channels = {inspect.signature(bus).parameters["channel"].default for bus in buses}

    assert len(channels) == 1


async def test_a_bus_hears_more_keys_than_a_notification_takes(library: _Library, key_prefix: str) -> None:
    await library.open()
    bus = library.bus(channel=f"many_{key_prefix.rstrip(':')}")
    keys = [f"{key_prefix}{index}" for index in range(1000)]

    heard = await _heard(library, bus, functools.partial(bus.publish, keys), lambda found: len(found) >= 1000)

    assert sorted(heard) == sorted(keys)


async def test_a_bus_over_a_connection_that_is_lost_drops_every_copy_and_subscribes_again(
    library: _Library,
    postgres_table: str,
    key_prefix: str,
) -> None:
    await library.open()
    channel = f"lost_{key_prefix.rstrip(':')}"
    bus = library.bus(channel=channel)
    near_class, memory = (
        (NearCacheBackend, MemoryBackend())
        if library.name == "psycopg"
        else (AsyncNearCacheBackend, AsyncMemoryBackend())
    )
    near: Any = near_class(memory, library.backend(), local_ttl=600, invalidation=Invalidation(bus))  # type: ignore[arg-type]
    key = f"{key_prefix}k"
    await call(near.set, key, b"before", ttl=60)
    # a near cache subscribes with its first copy
    assert await _reads(near, key, b"before")
    await _until(lambda: _is_subscribed(postgres_table, channel))

    async with await psycopg.AsyncConnection.connect(postgres_table, autocommit=True) as other:
        await other.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE %s AND pid <> pg_backend_pid()",
            (f"%{channel}%",),
        )
        await other.execute("UPDATE pashe_cache SET value = %s WHERE key = %s", (b"after", key.encode()))

    await _until(lambda: _reads(near, key, b"after"))
    await _until(lambda: _is_subscribed(postgres_table, channel))
    await call(getattr(near, "close" if library.name == "psycopg" else "aclose"))


async def test_a_bus_that_stops_gives_its_connection_back(
    library: _Library, postgres_table: str, key_prefix: str
) -> None:
    await library.open()
    channel = f"stop_{key_prefix.rstrip(':')}"
    await _heard(library, library.bus(channel=channel), lambda: None, lambda _: True)

    await _until(lambda: _is_not_subscribed(postgres_table, channel))
    assert await call(library.backend().get, "missing") is None


async def test_a_bus_over_a_postgres_that_is_down_lets_the_cache_answer() -> None:
    pool = LazyAsyncConnectionPool("postgresql://postgres@127.0.0.1:1/postgres", open=False, timeout=0.2)
    near = AsyncNearCacheBackend(
        AsyncMemoryBackend(),
        with_psycopg.AsyncPsycopgBackend(pool),
        invalidation=Invalidation(with_psycopg.AsyncPsycopgBus(pool)),
    )
    cache = AsyncCache(near)

    @cache(ttl=60, key="k")
    async def load() -> int:
        return 1

    assert await load() == 1
    await cache.aclose()
    await pool.close()


async def _heard(
    library: _Library,
    bus: Any,
    publish: Callable[[], Any],
    is_enough: Callable[[list[str]], bool],
) -> list[str]:
    """What a stream of bus hears after it is subscribed, until is_enough."""
    found: list[str] = []
    if library.name == "psycopg":

        def read() -> None:
            with contextlib.closing(bus.subscribe()) as stream:
                assert next(stream) is None
                publish()
                deadline = time.monotonic() + 10
                while not is_enough(found) and time.monotonic() < deadline:
                    heard: list[str] | None = next(stream)
                    found.extend(heard or [])

        await asyncio.to_thread(read)
        return found
    async with contextlib.aclosing(bus.subscribe()) as stream:
        assert await anext(stream) is None
        await call(publish)
        while not is_enough(found):
            keys: list[str] | None = await asyncio.wait_for(anext(stream), 10)
            found.extend(keys or [])
    return found


async def _until(holds: Callable[[], Any]) -> None:
    deadline = time.monotonic() + 10
    while not await holds():
        assert time.monotonic() < deadline
        await asyncio.sleep(0.02)


async def _reads(near: Any, key: str, value: bytes) -> bool:
    return bool(await call(near.get, key) == value)


async def _is_subscribed(url: str, channel: str, *, subscribers: int = 1) -> bool:
    async with await psycopg.AsyncConnection.connect(url) as connection:
        cursor = await connection.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE query ILIKE %s", (f'listen "{channel}"%',)
        )
        row = await cursor.fetchone()
    assert row is not None
    return bool(row[0] >= subscribers)


async def _is_not_subscribed(url: str, channel: str) -> bool:
    return not await _is_subscribed(url, channel)


@contextlib.asynccontextmanager
async def _each(url: str) -> AsyncIterator[list[Any]]:
    libraries = [_Library(name, url) for name in _LIBRARIES]
    for library in libraries:
        await library.open()
    yield [library.backend() for library in libraries]
    for library in libraries:
        await library.close()


@contextlib.asynccontextmanager
async def _near_caches(url: str, channel: str) -> AsyncIterator[list[Any]]:
    libraries = [_Library(name, url) for name in _LIBRARIES]
    nears: list[Any] = []
    for library in libraries:
        await library.open()
        backend, bus = library.backend(), library.bus(channel=channel)
        if library.name == "psycopg":
            nears.append(NearCacheBackend(MemoryBackend(), backend, local_ttl=600, invalidation=Invalidation(bus)))
        else:
            nears.append(
                AsyncNearCacheBackend(AsyncMemoryBackend(), backend, local_ttl=600, invalidation=Invalidation(bus))
            )
    # a near cache subscribes with its first copy
    await call(nears[0].set, channel, b"warm", ttl=60)
    for near in nears:
        await call(near.get, channel)
    await _until(lambda: _is_subscribed(url, channel, subscribers=len(nears)))
    # subscribed as the near caches see it: only then a read keeps a copy, which the bus alone can drop
    for near in nears:
        await (
            await_subscribed(near)
            if isinstance(near, AsyncNearCacheBackend)
            else asyncio.to_thread(wait_subscribed, near)
        )
    yield nears
    for library, near in zip(libraries, nears, strict=True):
        await call(getattr(near, "close" if library.name == "psycopg" else "aclose"))
        await library.close()
