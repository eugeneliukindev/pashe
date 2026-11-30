# One read per request

A request often needs the same data in several places: the view, a permission check, a
template. Each call reads the backend, and over Redis that's a round trip each time. Let's make
one request read each key once.

Wrap the request in [`pashe.memo()`][pashe.memo]:

=== "Sync"

    ```python hl_lines="25-27"
    --8<-- "caching_functions/memo_sync.py"
    ```

=== "Async"

    ```python hl_lines="25-27"
    --8<-- "caching_functions/memo_async.py"
    ```

The first call of a key reads the backend. The other calls of that key in the block take its
answer from memory: `can_edit` gets the user without a round trip.

It holds for every cache, in the thread or the task of the block and the tasks it starts. A
middleware is a good place for it: one block per request.

## What the block forgets

A `set`, a `delete` or a `refresh` of a key in the block forgets that key's answer, and any
invalidation forgets them all. So a write in the request is read back as it is now. When the
block ends, the memory goes with it: nothing lives from one request to the next.

!!! info "And a near cache?"

    A [near cache](../setup/near-cache.md) keeps copies between requests, and a bus drops them
    when keys change. `memo` keeps them for one request, so it needs no bus. You can use both.

A batch takes the items the block has from memory, and reads the others in one call.

## Recap

- `with pashe.memo():` around a request reads each key once.
- Writes and invalidations in the block are seen at once.
- Next: [When the source is slow or fails](../options/index.md).
