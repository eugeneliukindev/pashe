# PsycopgBackend

[`PsycopgBackend`][pashe.contrib.psycopg.PsycopgBackend] stores entries in a table of Postgres 14 or later, for a
service that has Postgres and no Redis. Every process that uses the same table shares the entries.

!!! note ""

    Needs the [`psycopg` extra](../../installation.md#backends-and-buses), or the [`asyncpg`
    extra](../../installation.md#backends-and-buses) for async code.

psycopg also needs libpq: install `psycopg[binary]`, or the libpq of your system.

## Basic usage

Make a pool, give it to the backend, and create the table once, with [`create_table`](#create_table):

=== "Sync"

    ```python hl_lines="4 12 18"
    --8<-- "backends/postgres_sync.py"
    ```

=== "Async, psycopg"

    ```python hl_lines="4 12 18"
    --8<-- "backends/postgres_async.py"
    ```

=== "Async, asyncpg"

    ```python hl_lines="9-10"
    --8<-- "backends/asyncpg_async.py"
    ```

## Parameters

### `pool`

[`pool`][pashe.contrib.psycopg.PsycopgBackend(pool)] is yours: open it before the first call, and close it after the
cache. The backend never does.
[`AsyncPsycopgBackend`][pashe.contrib.psycopg.AsyncPsycopgBackend] of psycopg takes an `AsyncConnectionPool`, and
[`AsyncpgBackend`][pashe.contrib.asyncpg.AsyncpgBackend] a pool of asyncpg. They share a table: tags, locks and rate
limits too.

#### Timeouts

With psycopg set two. `timeout` of the pool is 30 seconds by default, and each call would wait that long for a Postgres
that's down. `statement_timeout` of its connections is none by default, so a query may hang a call. With asyncpg the
backend has a [`timeout`](#timeout) for both.

#### Autocommit

Each query of the backend is one statement, atomic on its own. `autocommit=True` spares psycopg the `BEGIN` and the
`COMMIT` around it, two more round trips. asyncpg starts no transaction.

#### PgBouncer

In transaction mode, before PgBouncer 1.21, turn prepared statements off: `prepare_threshold=None` with psycopg,
`statement_cache_size=0` with asyncpg.

### `table`

[`table`][pashe.contrib.psycopg.PsycopgBackend(table)] is where the entries are, `pashe_cache` by default. It may name
a schema, such as `cache.entries`, which must be there already. The name is of lower case letters, digits and `_`.

### `timeout`

asyncpg doesn't limit the wait for a connection of a busy pool, so `AsyncpgBackend`
does: [`timeout`][pashe.contrib.asyncpg.AsyncpgBackend(timeout)], 1 second by default, is the most a call waits
for a connection and its answer. Then it raises `BackendError`.

### `breaker`

[`breaker`][pashe.contrib.psycopg.PsycopgBackend(breaker)] skips a server that's down: see [CircuitBreaker](../breakers/circuit-breaker.md).

## Methods

### `create_table`

[`create_table`][pashe.contrib.psycopg.PsycopgBackend.create_table] creates the table unless there is one. Any number
of processes may call it at once. In a migration, write the same by hand:

```sql
CREATE UNLOGGED TABLE IF NOT EXISTS pashe_cache (
    key bytea PRIMARY KEY,
    value bytea NOT NULL,
    expires_at timestamptz NOT NULL
) WITH (fillfactor = 80);
```

!!! warning "A crash of Postgres empties the table"

    An `UNLOGGED` table isn't written to the log of Postgres, so writes are cheap. After a crash it is empty: results are
    misses, and locks and the counts of rate limits are gone. Replicas have none of it, so a failover starts empty too.
    When entries must outlive a crash, create the table without `UNLOGGED`.

### `delete_expired`

Postgres has no TTL, so an expired entry stays in the table, and no read returns it. A write deletes up to 1000 of them,
by a chance of one in a thousand for each row it wrote, so the table doesn't grow faster than it shrinks.
[`delete_expired`][pashe.contrib.psycopg.PsycopgBackend.delete_expired] deletes them all: call it on a schedule when
the table grows past what you want.

## Limits

- A key longer than an index of Postgres takes, about 2700 bytes, raises `EntryTooLargeError`.
- `delete_all` reads the whole table: there is no index by the start of a key.
- A write makes dead rows, which autovacuum removes: a busy cache needs it on.
- A query goes to the primary: a replica refuses writes, and has none of the table.

## Choosing a library

| You have | Use |
| --- | --- |
| sync code | `PsycopgBackend` of `pashe.contrib.psycopg` |
| async code on psycopg, such as SQLAlchemy with `postgresql+psycopg` | `AsyncPsycopgBackend` of `pashe.contrib.psycopg` |
| async code on asyncpg | `AsyncpgBackend` of `pashe.contrib.asyncpg` |
| copies in each process | one of these behind a [near cache](near-cache-backend/index.md), with [`PsycopgBus`](near-cache-backend/invalidation/postgres-bus.md) |
