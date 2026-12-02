# Fallback

[`Fallback`][pashe.options.Fallback] keeps results in memory while the backend is down.

| | |
| --- | --- |
| Import | `from pashe.options import Fallback` |
| Needs | a [`Cache`](index.md) over a backend that may be down |

## Basic usage

Redis goes down. Your cached functions keep working: each call loads from the source, and the error goes to
`on_error`. But now every call hits the source. Give the cache a fallback, and the source gets one load per key and
process instead:

=== "Sync"

    ```python hl_lines="39"
    --8<-- "staleness/fallback_sync.py"

    --8<-- "staleness/fallback_sync.use"
    ```

=== "Async"

    ```python hl_lines="41"
    --8<-- "staleness/fallback_async.py"

    --8<-- "staleness/fallback_async.use"
    ```

```text title="without"
time    your code                 @cache            Redis              database
            |                       |                 |                   |
0 s         |----- get_user(1) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Ada ---------|<--------------- Ada ----------------|
            |                       |                 |                   |
1 s         |----- get_user(1) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Ada ---------|<--------------- Ada ----------------|
            |                       |                 |                   |
30 s        |                       |                 |                   |
            |                       |                 |                   |
31 s        |----- get_user(1) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Ada ---------|<--------------- Ada ----------------|
```

```text title="with Fallback(MemoryBackend())"
time    your code                 @cache            Redis              database
            |                       |                 |                   |
0 s         |----- get_user(1) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Ada ---------|<--------------- Ada ----------------|
            |                       |                 |                   |
1 s         |----- get_user(1) ---->|------ GET ----->|                   |
            |<-------- Ada ---------|<---- fails -----|                   |
            |                       |                 |                   |
            |                       |                 |                   |
            |                       |                 |                   |
30 s    ======================== Fallback.ttl=30 ends =========================
            |                       |                 |                   |
31 s        |----- get_user(1) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Ada ---------|<--------------- Ada ----------------|
```

1. While Redis answers, calls use it, and the fallback is left alone.
2. While Redis is down, a call looks in the fallback: the memory of its process.
3. On a miss there, it runs the function, and the fallback keeps the result for 30 seconds.

[Survive a Redis outage](../../recipes/outage.md) runs this with a Redis that is down.

## Parameters

### `backend`

[`backend`][pashe.options.Fallback(backend)] is where the results are stored, usually a `MemoryBackend`.

### `ttl`

While Redis is down, `invalidate_tags` and `invalidate_all` can't reach the fallback. So a result
stays there for at most [`Fallback.ttl`][pashe.options.Fallback(ttl)], 30 seconds by default.
A longer TTL spares the source more; a shorter one means calls get old results for less time.

## What an outage is

Only a failure the same call might get past later: a lost connection or a timeout, a Redis that loads its data, a
cluster that moves slots or fails over, a full Redis, a Postgres that shuts down or has no connection left, a SQLite
file another process holds too long. Those raise `BackendError`, and the cache works around them. A refused login, a
missing permission (`NOPERM`) or a command Redis rejects is not an outage: no wait fixes it, so it reaches your call
as the error of the library: redis-py, psycopg, asyncpg or sqlite3.

## Values

It serves [values](values.md#failures) too.

## Choosing one

| You have | Use | See |
| --- | --- | --- |
| a Redis outage shouldn't send every call to the source | `fallback=Fallback(MemoryBackend())` | [Basic usage](#basic-usage) |
| a Redis that's down makes every call wait for its timeout | `CircuitBreaker` given to `RedisBackend` | [CircuitBreaker](../backends/circuit-breaker/index.md) |
| no Redis outage worth planning for, as with memory or SQLite | neither | |
