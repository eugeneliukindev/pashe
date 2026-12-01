# PostgresBackend

```python
from pashe.contrib.asyncpg import AsyncPostgresBackend
from pashe.contrib.psycopg import AsyncPostgresBackend, PostgresBackend
```

[`PostgresBackend`][pashe.contrib.psycopg.PostgresBackend] keeps entries in a table of Postgres 14 or later, for a
service that has Postgres and no Redis.

Needs: the `psycopg` extra, or the `asyncpg` extra for async code. Both bring the library of that name. psycopg also
needs libpq: install `psycopg[binary]`, or the libpq of your system.

## Basic usage

Create the table once, with [`create_table`](#create_table):

=== "Sync"

    ```python hl_lines="9 15"
    --8<-- "backends/postgres_sync.py"
    ```

=== "Async, psycopg"

    ```python hl_lines="9 15"
    --8<-- "backends/postgres_async.py"
    ```

=== "Async, asyncpg"

    ```python hl_lines="9 10"
    --8<-- "backends/asyncpg_async.py"
    ```

Every process that uses the same table shares the entries, tags, locks and rate limits, whichever of the two libraries
it runs on.

## Parameters

### `pool`

[`pool`][pashe.contrib.psycopg.PostgresBackend(pool)] is a pool of `psycopg_pool` or of asyncpg. It's yours: open it
before the first call, and close it after the cache. With psycopg give it two timeouts: `timeout` of the pool, which
is 30 seconds by default, so each call would wait that long for a Postgres that's down, and `statement_timeout` of its
connections, as a query with none may hang a call. Through
PgBouncer in transaction mode, before its version 1.21, turn prepared statements off: `prepare_threshold=None` with
psycopg, `statement_cache_size=0` with asyncpg.

### `table`

[`table`][pashe.contrib.psycopg.PostgresBackend(table)] is where the entries are, `pashe_cache` by default. It may name
a schema, such as `cache.entries`, which must be there already. The name is of lower case letters, digits and `_`.

### `timeout`

asyncpg doesn't limit the wait for a connection of a busy pool, so `AsyncPostgresBackend` of `pashe.contrib.asyncpg`
does: [`timeout`][pashe.contrib.asyncpg.AsyncPostgresBackend(timeout)], 1 second by default, is the most a call waits
for a connection and its answer. Then it raises `BackendError`.

### `breaker`

It skips a server that's down: see [CircuitBreaker](circuit-breaker/index.md).

## Methods

### `create_table`

[`create_table`][pashe.contrib.psycopg.PostgresBackend.create_table] creates the table unless there is one. Any number
of processes may call it at once. In a migration, write the same by hand:

```sql
CREATE UNLOGGED TABLE IF NOT EXISTS pashe_cache (
    key bytea PRIMARY KEY,
    value bytea NOT NULL,
    expires_at timestamptz NOT NULL
) WITH (fillfactor = 80);
```

### `delete_expired`

Postgres has no TTL, so an expired entry stays in the table, and no read returns it. One write in a thousand deletes up
to 1000 of them. [`delete_expired`][pashe.contrib.psycopg.PostgresBackend.delete_expired] deletes them all: call it on
a schedule when the table grows past what you want.

## Crashes and replicas

The table is `UNLOGGED`: Postgres doesn't write it to its log, so writes are cheap and don't reach replicas. After a
crash of Postgres the table is empty. For results that's a miss, but locks and the counts of rate limits go too, as
with a Redis that keeps nothing on disk. When they must outlive a crash, create the table without `UNLOGGED`.

A failover to a replica starts with no entries, and reads of a replica fail: give the pool the address of the primary.

## Limits

- A key longer than an index of Postgres takes, about 2700 bytes, raises `ValueTooLargeError`.
- `delete_all` reads the whole table, as there is no index by the start of a key.
- A statement waits for a row that another transaction holds. pashe runs each statement on its own, so only a
  transaction of yours on that table may hold one for long.
- Writes make dead rows, which autovacuum removes. A busy cache needs it on.

## Near cache

For copies in each process take [`PostgresBus`](near-cache-backend/postgres-bus.md).
