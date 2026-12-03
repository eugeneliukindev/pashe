# Postgres bus

[`PsycopgBus`][pashe.contrib.psycopg.PsycopgBus] works over `LISTEN` and `NOTIFY` of Postgres. The near cache that
writes publishes the keys it changed, and every other one drops its copies of them.

!!! note ""

    Needs a [`NearCacheBackend`](../index.md) that takes it as its `bus`, in several processes, and the
    [`psycopg`](../../../../installation.md#backends-and-buses) or the [`asyncpg`
    extra](../../../../installation.md#backends-and-buses).

## Basic usage

Pass it to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python hl_lines="5 16"
    --8<-- "backends/postgres_bus_sync.py"
    ```

=== "Async, psycopg"

    ```python hl_lines="5 16"
    --8<-- "backends/postgres_bus_async.py"
    ```

=== "Async, asyncpg"

    ```python hl_lines="13"
    --8<-- "backends/asyncpg_bus_async.py"
    ```

## How it works

The near cache may be in front of any backend.

## Give it a pool

[`pool`][pashe.contrib.psycopg.PsycopgBus(pool)] is the pool of the backend, or another one of the same database.
While a near cache is subscribed, it holds one connection of the pool, so the pool has to have more than one.

!!! warning "Not through PgBouncer in transaction mode"

    It gives a connection to another client after each transaction, so a `LISTEN` is lost, and no error tells you.
    Give the bus a pool that connects to Postgres itself. The pool of the backend may go through PgBouncer.

## Name the channel

Give every process of one cache the same [`channel`][pashe.contrib.psycopg.PsycopgBus(channel)], `pashe_invalidation`
by default, from 1 to 63 bytes. Two caches that shouldn't hear each other get different channels.
[`AsyncPsycopgBus`][pashe.contrib.psycopg.AsyncPsycopgBus] of psycopg and
[`AsyncpgBus`][pashe.contrib.asyncpg.AsyncpgBus] share the channel.

## Bound the wait

Of `pashe.contrib.asyncpg` alone: [`timeout`][pashe.contrib.asyncpg.AsyncpgBus(timeout)], 1 second by default,
is the most a publish waits, and a near cache until it is subscribed. With psycopg the pool has a `timeout` of its own.

## Skip a dead server

Give the bus the [`breaker`][pashe.contrib.psycopg.PsycopgBus(breaker)] of the backend over the same Postgres, so both
skip it together: see [CircuitBreaker](../../../breakers/circuit-breaker.md).

## Publish writes that skip pashe

Writes that skip every near cache aren't published: [`publish`][pashe.contrib.psycopg.PsycopgBus.publish] them
yourself, as with [`RedisPubSubBus`](redis-pubsub-bus.md#publish-writes-that-skip-pashe).

## Many writes

Postgres takes one lock for the whole server as a transaction with a `NOTIFY` commits. Under many writes,
transactions wait for each other there: take [`RedisPubSubBus`](redis-pubsub-bus.md) or [`AsyncNATSBus`](nats-bus.md).
