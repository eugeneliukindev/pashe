# Memo

```python
import pashe
```

A request often needs the same data in several places: the view, a permission check, a template. Each call reads the
backend, and over Redis that's a round trip each time. [`memo`][pashe.memo] makes one request read each key once.

## Basic usage

Wrap the request in `pashe.memo()`:

=== "Sync"

    ```python hl_lines="6-8 30 33 43"
    --8<-- "caching_functions/memo_sync.py"

    --8<-- "caching_functions/memo_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32-34 37 47"
    --8<-- "caching_functions/memo_async.py"

    --8<-- "caching_functions/memo_async.use"
    ```

## How it works

=== "with pashe.memo()"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant view as show_profile
        participant cache@{ "type": "collections" }
        participant Redis@{ "type": "database" }
        view->>cache: get_user(1)
        cache->>Redis: GET
        Redis-->>cache: Ada
        cache-->>view: Ada
        view->>cache: get_user(1)
        cache-->>view: Ada
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant view as show_profile
        participant cache@{ "type": "collections" }
        participant Redis@{ "type": "database" }
        view->>cache: get_user(1)
        cache->>Redis: GET
        Redis-->>cache: Ada
        cache-->>view: Ada
        view->>cache: get_user(1)
        cache->>Redis: GET
        Redis-->>cache: Ada
        cache-->>view: Ada
    ```

The first call of a key reads the backend. The other calls of that key in the block take its
answer from memory: `can_edit` gets the user without a round trip.

## Read each key once per request

[`pashe.memo()`][pashe.memo] is a `with` block: what a call of it read is kept until its end.

### Scope

It holds for every cache, in the thread or the task of the block and the tasks it starts.

!!! tip "Open it in a middleware"

    Then each request gets one block.

### Writes

A `set`, a `delete` or a `refresh` of a key in the block forgets that key's answer, and any
invalidation forgets them all. So a write in the request is read back as it is now. When the
block ends, the memory goes with it: nothing lives from one request to the next.

### Batches

A batch takes the items the block has from memory, and reads the others in one call.

### Near cache

`memo` keeps answers for one request, so it needs no bus. A [near cache](backends/near-cache-backend/index.md) keeps
copies between requests. You can use both.

## Make every call load

[`no_cache`][pashe.no_cache] makes the calls of a block load.
Inside `with pashe.no_cache()`, every cached call loads, and stores what it loaded for
the calls after the block. [`bypass_when`](../integrations/http-caching/cache-headers.md#let-staff-skip-the-cache) does this for a
request that asks for fresh data.

=== "Sync"

    ```python hl_lines="4-6 32 46"
    --8<-- "methods/no_cache_sync.py"

    --8<-- "methods/no_cache_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 35 49"
    --8<-- "methods/no_cache_async.py"

    --8<-- "methods/no_cache_async.use"
    ```
