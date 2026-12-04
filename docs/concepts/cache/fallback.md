# Fallback

While Redis is down, your cached functions keep working, but every call hits the source.
[`Fallback`][pashe.options.Fallback] keeps results in memory while the backend is down. It goes to `Cache(...)` alone:
every function of the cache shares it.

## Basic usage

Give it to the cache as its `fallback`:

=== "Sync"

    ```python hl_lines="8-11 36 39"
    --8<-- "staleness/fallback_sync.py"

    --8<-- "staleness/fallback_sync.use"
    ```

=== "Async"

    ```python hl_lines="9-12 38 41"
    --8<-- "staleness/fallback_async.py"

    --8<-- "staleness/fallback_async.use"
    ```

## How it works

Without a fallback, each call loads from the source while Redis is down, and the error goes to `on_error`. With one,
the source gets one load per key and process instead:

=== "with Fallback(MemoryBackend())"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant redis@{ "type": "database", "alias": "Redis" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: get_user(1)
        cache->>redis: GET
        redis-->>cache: fails
        cache->>db: SELECT
        db-->>cache: Ada
        cache-->>code: Ada
        rect rgba(128, 128, 128, 0.1)
            Note over code,db: the fallback answers
            code->>cache: 1 s, get_user(1)
            cache->>redis: GET
            redis-->>cache: fails
            cache-->>code: Ada
        end
        Note over code,db: 30 s, Fallback.ttl=30 ends
        code->>cache: 31 s, get_user(1)
        cache->>redis: GET
        redis-->>cache: fails
        cache->>db: SELECT
        db-->>cache: Ada
        cache-->>code: Ada
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant redis@{ "type": "database", "alias": "Redis" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: get_user(1)
        cache->>redis: GET
        redis-->>cache: fails
        cache->>db: SELECT
        db-->>cache: Ada
        cache-->>code: Ada
        code->>cache: 1 s, get_user(1)
        cache->>redis: GET
        redis-->>cache: fails
        cache->>db: SELECT
        db-->>cache: Ada
        cache-->>code: Ada
        code->>cache: 31 s, get_user(1)
        cache->>redis: GET
        redis-->>cache: fails
        cache->>db: SELECT
        db-->>cache: Ada
        cache-->>code: Ada
    ```

1. While Redis answers, calls use it, and the fallback is left alone.
2. While Redis is down, a call looks in the fallback: the memory of its process.
3. On a miss there, it runs the function, and the fallback keeps the result for 30 seconds.

It serves [values](values.md#failures) too.

[Survive a Redis outage](../../recipes/outage.md) runs this with a Redis that is down.

## Choose where results go

[`backend`][pashe.options.Fallback(backend)] is where the results are stored, usually a `MemoryBackend`.

## Bound how old a result gets

A result stays in the fallback for at most [`Fallback.ttl`][pashe.options.Fallback(ttl)], 30 seconds by default. A
longer TTL spares the source more; a shorter one means calls get old results for less time.

!!! warning "An invalidation doesn't reach the fallback"

    While Redis is down, `invalidate_tags` and `invalidate_all` can't reach it, so its results stay until its `ttl`
    ends.

## What an outage is

Only a failure the same call might get past later: a lost connection or a timeout, a Redis that loads its data, a
cluster that moves slots or fails over, a full Redis, a Postgres that shuts down or has no connection left, a SQLite
file another process holds too long. Those raise `BackendError`, and the cache works around them. A refused login, a
missing permission (`NOPERM`) or a command Redis rejects is not an outage: no wait fixes it, so it reaches your call
as the error of the library: redis-py, psycopg, asyncpg or sqlite3.

## Choosing one

- A Redis outage shouldn't send every call to the source: `fallback=Fallback(MemoryBackend())`.
- A Redis that's down makes every call wait for its timeout: a [`CircuitBreaker`](../breakers/circuit-breaker.md) given
  to `RedisBackend`.
- No Redis outage is worth planning for, as with memory or SQLite: neither.
