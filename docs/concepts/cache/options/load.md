# Load limits

[`Load`][pashe.options.Load] limits what a load may cost the source.

Give it to `Cache(...)` for every function of the cache, or to `@cache(...)` for one: see
[where each option goes](index.md#where-each-option-goes).

## Basic usage

[`Stampede`](stampede.md) makes the callers of one key share a load. But a source can still drown in loads of different
keys, such as a database with a pool of ten connections. Say how many may run at once:

=== "Sync"

    ```python hl_lines="5-7 29 32"
    --8<-- "stampedes/max_at_once_sync.py"

    --8<-- "stampedes/max_at_once_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32 35"
    --8<-- "stampedes/max_at_once_async.py"

    --8<-- "stampedes/max_at_once_async.use"
    ```

## How it works

Two calls of different keys at once:

=== "with max_at_once=1"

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
        par call 1
            c1->>cache: 0 s, get_report("done")
            cache->>db: SELECT
        and call 2
            c2->>cache: 0 s, get_report("pending")
            Note over c2: waits
        end
        db-->>cache: 5 s, 1
        cache-->>c1: 1
        cache->>db: SELECT
        db-->>cache: 10 s, 1
        cache-->>c2: 1
    ```

=== "without"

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
        par call 1
            c1->>cache: 0 s, get_report("done")
            cache->>db: SELECT
        and call 2
            c2->>cache: 0 s, get_report("pending")
            cache->>db: SELECT
        end
        db-->>cache: 5 s, 1
        cache-->>c1: 1
        db-->>cache: 1
        cache-->>c2: 1
    ```

## Bound the loads at once

[`max_at_once`][pashe.options.Load(max_at_once)]: a call over the limit waits for a free place. If there's a stale
result for it, the call returns that result right away instead, and your hooks get an `LoadLimitError`. A batch counts
as one load.

!!! warning "The limit is per process"

    Eight workers with `max_at_once=10` send up to 80 loads at once.

## Stop a load that hangs

`Stale(if_slow=...)` answers a slow call, but the load still runs to its end. A source that hangs
holds a task, and a place of `max_at_once`, for as long as it hangs. Give the call a hard limit
with [`timeout`][pashe.options.Load(timeout)].

```python hl_lines="4-6 8 16"
--8<-- "stampedes/timeout_async.py"
```

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    participant code as your code
    participant cache@{ "type": "collections" }
    participant api as API
    code->>cache: 0 s, get_quote("AAPL")
    cache->>api: GET
    Note over code: waits
    rect rgba(128, 128, 128, 0.1)
        Note over code,api: 2 s, timeout=2 ends: the load is cancelled
        cache-->>code: LoadTimeoutError
        cache->>api: cancelled
    end
```

`timeout` counts the wait for a place and the load together. A call past it has its load
cancelled and raises [`LoadTimeoutError`][pashe.errors.LoadTimeoutError], with the `key` and the
`timeout_seconds` as its fields. `Stale(if_error=...)` answers it as any other error of the load.

!!! warning "Only `AsyncCache` takes a timeout"

    A `def` load can't be stopped from outside its thread, so `Cache` refuses a `timeout` when you
    decorate the function.
