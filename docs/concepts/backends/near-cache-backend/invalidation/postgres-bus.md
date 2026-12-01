# PostgresBus

[`PostgresBus`][pashe.contrib.psycopg.PostgresBus] works over `LISTEN` and `NOTIFY` of Postgres. The near cache that
writes publishes the keys it changed, and every other one drops its copies of them.

Needs: an [`Invalidation`](index.md) of a [`NearCacheBackend`](../index.md), in several processes, and the
`psycopg` or the `asyncpg` extra.

## Basic usage

Pass it to the near cache in its [`invalidation`][pashe.backends.NearCacheBackend(invalidation)]:

=== "Sync"

    ```python hl_lines="17"
    --8<-- "backends/postgres_bus_sync.py"
    ```

=== "Async, psycopg"

    ```python hl_lines="17"
    --8<-- "backends/postgres_bus_async.py"
    ```

=== "Async, asyncpg"

    ```python hl_lines="14"
    --8<-- "backends/asyncpg_bus_async.py"
    ```

[`AsyncPostgresBus`][pashe.contrib.psycopg.AsyncPostgresBus] of psycopg and
[`AsyncPostgresBus`][pashe.contrib.asyncpg.AsyncPostgresBus] of asyncpg share the channel. The near cache may be in
front of any backend.

## Parameters

### `pool`

[`pool`][pashe.contrib.psycopg.PostgresBus(pool)] is the pool of the backend, or another one of the same database.
While a near cache is subscribed, it holds one connection of the pool, so the pool has to have more than one.

!!! warning "Not through PgBouncer in transaction mode"

    It gives a connection to another client after each transaction, so a `LISTEN` is lost, and no error tells you.
    Give the bus a pool that connects to Postgres itself. The pool of the backend may go through PgBouncer.

### `channel`

Give every process of one cache the same [`channel`][pashe.contrib.psycopg.PostgresBus(channel)], `pashe_invalidation`
by default, from 1 to 63 bytes. Two caches that shouldn't hear each other get different channels.

### `timeout`

Of `pashe.contrib.asyncpg` alone: [`timeout`][pashe.contrib.asyncpg.AsyncPostgresBus(timeout)], 1 second by default,
is the most a publish waits, and a near cache until it is subscribed. With psycopg the pool has a `timeout` of its own.

### `breaker`

Give the bus the [`breaker`][pashe.contrib.psycopg.PostgresBus(breaker)] of the backend over the same Postgres, so both
skip it together: see [CircuitBreaker](../../circuit-breaker/index.md).

## Methods

### `publish`

Writes that skip every near cache aren't published: [`publish`][pashe.contrib.psycopg.PostgresBus.publish] them
yourself, as with [`RedisPubSubBus`](redis-pubsub-bus.md#publish).

## Many writes

Postgres takes one lock for the whole server as a transaction with a `NOTIFY` commits. Under many writes,
transactions wait for each other there: take [`RedisPubSubBus`](redis-pubsub-bus.md) or [`AsyncNATSBus`](nats-bus.md).
