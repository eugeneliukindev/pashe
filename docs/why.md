# Why pashe

A decorator over a dictionary caches a function in ten lines. A service needs more: many processes, data that changes,
sources that fail, and results that keep their types. Here's what pashe does about each.

## Your types come back

A stored result is decoded as the return annotation of your function, so a hit gives the same type as a miss. A type
the codec can't give back is refused when you decorate, not at the first hit in production.

=== "Sync"

    ```python hl_lines="36"
    --8<-- "caching_functions/types_sync.py"

    --8<-- "caching_functions/types_sync.use"
    ```

=== "Async"

    ```python hl_lines="39"
    --8<-- "caching_functions/types_async.py"

    --8<-- "caching_functions/types_async.use"
    ```

Learn more: [Types](concepts/cache/codecs/types.md).

## An old answer instead of a wait

When a result is past its TTL, calls may get it at once while one caller refreshes it.

=== "Sync"

    ```python hl_lines="35"
    --8<-- "staleness/while_revalidate_sync.py"

    --8<-- "staleness/while_revalidate_sync.use"
    ```

=== "Async"

    ```python hl_lines="38"
    --8<-- "staleness/while_revalidate_async.py"

    --8<-- "staleness/while_revalidate_async.use"
    ```

Learn more: [Stale](concepts/cache/options/stale.md).

## An old answer instead of an error

The source goes down, and your service goes on.

=== "Sync"

    ```python hl_lines="23"
    --8<-- "staleness/if_error_seconds_sync.py"

    --8<-- "staleness/if_error_seconds_sync.use"
    ```

=== "Async"

    ```python hl_lines="23"
    --8<-- "staleness/if_error_seconds_async.py"

    --8<-- "staleness/if_error_seconds_async.use"
    ```

Learn more: [`if_error`](concepts/cache/options/stale.md#answer-while-the-source-is-down).

## One load instead of a thousand

Callers of a key that just ended share one load in their process, with nothing to set. `lock_ttl` shares it between
processes.

=== "share_loads=True, the default"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant c1 as call 1
        participant c2 as call 2
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        c1->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        c2->>cache: 1 s, get_price("Kettle")
        Note over c2: waits
        db-->>cache: 5 s, 40
        cache-->>c1: 40
        cache-->>c2: 40
    ```

=== "share_loads=False"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant c1 as call 1
        participant c2 as call 2
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        c1->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        c2->>cache: 1 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 5 s, 40
        cache-->>c1: 40
        db-->>cache: 6 s, 40
        cache-->>c2: 40
    ```

Learn more: [Stampede](concepts/cache/options/stampede.md).

## Tags that cost the same for one entry and for a million

An invalidation changes the version of a tag. It scans nothing, keeps no sets of keys, and reaches every process at
once.

=== "Sync"

    ```python hl_lines="32 38 45"
    --8<-- "invalidation/tags_sync.py"

    --8<-- "invalidation/tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 42 49"
    --8<-- "invalidation/tags_async.py"

    --8<-- "invalidation/tags_async.use"
    ```

Learn more: [tags](concepts/cache/tags.md).

## A cache that is down doesn't take you down

Your functions run, a fallback in memory keeps the source from drowning, and a breaker stops waiting for the server.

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

Learn more: [Fallback](concepts/cache/fallback.md) and [CircuitBreaker](concepts/breakers/circuit-breaker.md).

## Sync and async are one API

`Cache` is for `def`, `AsyncCache` for `async def`. The names are the same, and you await them on the async side. A
decorator refuses a function of the other side.

Learn more: [How it works](concepts.md#sync-and-async).

## The same code over memory, SQLite, Redis, Postgres and memcached

The line that makes the cache differs, and nothing else. Tests run in memory, production over Redis.

Learn more: [Backends](concepts/backends/index.md#which-processes-share-it).

## Nothing to install but what you use

The core is pure Python and needs no package: `pip install pashe` brings pashe alone. The client of Redis or Postgres,
msgspec, a compressor or the hook of your metrics come as extras, each when you name it.

Learn more: [Installation](installation.md#extras).

## More than results

The same backend gives you [locks](concepts/locks.md) and [rate limits](concepts/rate-limiter/index.md) across
processes, a [near cache](concepts/backends/near-cache-backend/index.md) of hot keys, and [HTTP caching
headers](integrations/http-caching/cache-headers.md) with the purge of a CDN.

Learn more: [Choosing](choosing.md).

## You see what it does

Every call tells the hooks how it was answered, and every error that was worked around.

Learn more: [Hooks](concepts/hooks/index.md), [PrometheusMetricsHook](concepts/hooks/prometheus.md),
[OpenTelemetryMetricsHook](concepts/hooks/opentelemetry-metrics.md).

## Mistakes fail at import

A key that names no parameter, options that can't work together, a type that won't come back: each is an error with a
sentence that tells what to do.

Learn more: [Usage errors](errors/usage.md).

## When not to use it

One process and nothing else? `cachetools` keeps objects as they are and needs no backend. See
[pashe and other libraries](deep-dive/comparison.md) and [What pashe doesn't do](deep-dive/non-goals.md).
