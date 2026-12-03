# memo and no_cache

```python
import pashe
```

A request often needs the same data in several places: the view, a permission check, a template. Each call reads the
backend, and over Redis that's a round trip each time. [`memo`][pashe.memo] makes one request read each key once.

## Basic usage

Wrap the request in `pashe.memo()`:

=== "Sync"

    ```python hl_lines="33 43"
    --8<-- "caching_functions/memo_sync.py"

    --8<-- "caching_functions/memo_sync.use"
    ```

=== "Async"

    ```python hl_lines="37 47"
    --8<-- "caching_functions/memo_async.py"

    --8<-- "caching_functions/memo_async.use"
    ```

## How it works

```text title="without"
         show_profile                   @cache                  Redis
              |                           |                       |
              |------- get_user(1) ------>|--------- GET -------->|
              |<---------- Ada -----------|<-------- Ada ---------|
              |                           |                       |
              |------- get_user(1) ------>|--------- GET -------->|
              |<---------- Ada -----------|<-------- Ada ---------|
```

```text title="with pashe.memo()"
         show_profile                   @cache                  Redis
              |                           |                       |
              |------- get_user(1) ------>|--------- GET -------->|
              |<---------- Ada -----------|<-------- Ada ---------|
              |                           |                       |
              |------- get_user(1) ------>|                       |
              |<---------- Ada -----------|                       |
```

The first call of a key reads the backend. The other calls of that key in the block take its
answer from memory: `can_edit` gets the user without a round trip.

## `memo`

[`pashe.memo()`][pashe.memo] is a `with` block: what a call of it read is kept until its end.

### Scope

It holds for every cache, in the thread or the task of the block and the tasks it starts. A
middleware is a good place for it: one block per request.

### Writes

A `set`, a `delete` or a `refresh` of a key in the block forgets that key's answer, and any
invalidation forgets them all. So a write in the request is read back as it is now. When the
block ends, the memory goes with it: nothing lives from one request to the next.

### Batches

A batch takes the items the block has from memory, and reads the others in one call.

### Near cache

A [near cache](backends/near-cache-backend/index.md) keeps copies between requests, and a bus drops them
when keys change. `memo` keeps them for one request, so it needs no bus. You can use both.

## `no_cache`

[`no_cache`][pashe.no_cache] makes the calls of a block load.
Inside `with pashe.no_cache()`, every cached call loads, and stores what it loaded for
the calls after the block. [`bypass_when`](../integrations/http-caching/cache-headers.md#bypass_when) does this for a
request that asks for fresh data.

=== "Sync"

    ```python hl_lines="46"
    --8<-- "methods/no_cache_sync.py"

    --8<-- "methods/no_cache_sync.use"
    ```

=== "Async"

    ```python hl_lines="49"
    --8<-- "methods/no_cache_async.py"

    --8<-- "methods/no_cache_async.use"
    ```
