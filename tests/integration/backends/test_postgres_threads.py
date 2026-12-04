"""What the sync Postgres backend of psycopg does as threads share it, and the options each library refuses."""

from __future__ import annotations

import inspect
import threading
from typing import Any

import psycopg_pool
import pytest
from psycopg.rows import dict_row

from pashe._internal.backends.postgres.errors import translated
from pashe.contrib import asyncpg as with_asyncpg
from pashe.contrib import psycopg as with_psycopg
from pashe.errors import BackendError, InvalidOptionsError


@pytest.mark.postgres
def test_the_table_is_made_once_however_many_processes_ask(postgres_table: str) -> None:
    with psycopg_pool.ConnectionPool(postgres_table, min_size=1, max_size=8, timeout=5) as pool:
        backend = with_psycopg.PsycopgBackend(pool, table="made_psycopg")

        threads = [threading.Thread(target=backend.create_table) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert backend.get("missing") is None


@pytest.mark.postgres
def test_rows_and_bytes_do_not_depend_on_the_settings_of_the_pool(postgres_table: str, key_prefix: str) -> None:
    options = {"row_factory": dict_row}
    with psycopg_pool.ConnectionPool(postgres_table, min_size=1, kwargs=options) as pool:
        backend = with_psycopg.PsycopgBackend(pool)

        backend.set(f"{key_prefix}k", b"1", ttl=60)

        assert backend.get(f"{key_prefix}k") == b"1"
        assert backend.incr(f"{key_prefix}n", 5) == 5


@pytest.mark.parametrize(
    "sqlstate",
    [
        pytest.param("08006", id="connection-failure"),
        pytest.param("40P01", id="deadlock"),
        pytest.param("53300", id="too-many-connections"),
        pytest.param("55P03", id="lock-not-available"),
        pytest.param("57014", id="query-canceled"),
        pytest.param("57P01", id="admin-shutdown"),
        pytest.param("58030", id="io-error"),
        pytest.param("25006", id="read-only-transaction"),
        pytest.param(None, id="no-sqlstate"),
    ],
)
def test_what_a_later_call_may_get_past_is_an_outage(sqlstate: str | None) -> None:
    assert isinstance(translated(Exception("down"), sqlstate), BackendError)


@pytest.mark.parametrize(
    "sqlstate",
    [
        pytest.param("42601", id="syntax-error"),
        pytest.param("42501", id="insufficient-privilege"),
        pytest.param("28P01", id="invalid-password"),
        pytest.param("22P02", id="invalid-text-representation"),
        pytest.param("XX000", id="internal-error"),
    ],
)
def test_what_no_wait_fixes_goes_up_as_it_is(sqlstate: str) -> None:
    assert translated(Exception("refused"), sqlstate) is None


@pytest.mark.parametrize(
    "table",
    [
        pytest.param("", id="empty"),
        pytest.param("Cache", id="upper-case"),
        pytest.param("a-b", id="with-a-hyphen"),
        pytest.param("a.b.c", id="three-part-name"),
        pytest.param("a;drop", id="with-a-semicolon"),
        pytest.param('a"b', id="with-a-quote"),
        pytest.param("1a", id="starts-with-a-digit"),
        pytest.param("a ", id="with-a-space"),
        pytest.param("\u0451", id="not-ascii"),
    ],
)
def test_a_table_that_needs_quotes_is_refused(table: str) -> None:
    pool = psycopg_pool.ConnectionPool("", open=False)

    with pytest.raises(InvalidOptionsError, match="table is"):
        with_psycopg.PsycopgBackend(pool, table=table)


@pytest.mark.parametrize(
    "channel",
    [
        pytest.param("", id="empty"),
        pytest.param("x" * 64, id="longer-than-postgres-keeps"),
    ],
)
def test_a_channel_postgres_would_cut_is_refused(channel: str) -> None:
    pool = psycopg_pool.ConnectionPool("", open=False)

    with pytest.raises(InvalidOptionsError, match="channel is"):
        with_psycopg.PsycopgBus(pool, channel=channel)


@pytest.mark.parametrize(
    "made",
    [
        pytest.param(with_psycopg.PsycopgBackend, id="backend"),
        pytest.param(with_psycopg.PsycopgBus, id="bus"),
        pytest.param(with_psycopg.AsyncPsycopgBackend, id="async-backend"),
        pytest.param(with_psycopg.AsyncPsycopgBus, id="async-bus"),
    ],
)
def test_another_thing_than_a_pool_is_refused(made: Any) -> None:
    with pytest.raises(TypeError, match="pool must be"):
        made("postgresql://localhost")


def test_the_buses_of_every_library_share_a_channel_by_default() -> None:
    buses = [with_psycopg.PsycopgBus, with_psycopg.AsyncPsycopgBus, with_asyncpg.AsyncpgBus]

    channels = {inspect.signature(bus).parameters["channel"].default for bus in buses}

    assert len(channels) == 1
