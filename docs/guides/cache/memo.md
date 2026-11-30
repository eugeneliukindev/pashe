# memo

A request often needs the same data in several places: the view, a permission check, a
template. Each call reads the backend, and over Redis that's a round trip each time. Let's make
one request read each key once.

!!! abstract "API Reference"

    [`memo`][pashe.memo]

## `memo`

Wrap the request in [`pashe.memo()`][pashe.memo]:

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

```text title="Who is asked"
request 1   MISS   you ---> memo ---> Redis ---> database    Ada
request 1   HIT    you ---> memo                             Ada
request 2   HIT    you ---> memo ---> Redis                  Ada
request 2   HIT    you ---> memo                             Ada
```

The first call of a key reads the backend. The other calls of that key in the block take its
answer from memory: `can_edit` gets the user without a round trip.

### Scope

It holds for every cache, in the thread or the task of the block and the tasks it starts. A
middleware is a good place for it: one block per request.

### Writes

A `set`, a `delete` or a `refresh` of a key in the block forgets that key's answer, and any
invalidation forgets them all. So a write in the request is read back as it is now. When the
block ends, the memory goes with it: nothing lives from one request to the next.

### Near cache

A [near cache](../backends/near-cache/index.md) keeps copies between requests, and a bus drops them
when keys change. `memo` keeps them for one request, so it needs no bus. You can use both.

### Batches

A batch takes the items the block has from memory, and reads the others in one call.
