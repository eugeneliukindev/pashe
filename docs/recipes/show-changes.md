# Show a change at once

You change a price, and the product page and every list of its category must show it.

## Write, then drop what depends on it

Tag a result with what it depends on. After the write, set the one you know and invalidate the rest:

=== "Sync"

    ```python hl_lines="32 38 46 47"
    --8<-- "shop/data_changes_sync.py"


    --8<-- "shop/data_changes_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 42 50 51"
    --8<-- "shop/data_changes_async.py"


    --8<-- "shop/data_changes_async.use"
    ```

## What happens

1. `set` stores the new price, so the next call needs no query.
2. `invalidate_tags` makes every list of the category a miss, in one call to the backend.
3. Both come after the write is committed: a read before it would store the old price again.

See [get, set, refresh, delete](../guides/cache/methods/index.md) and [tags](../guides/cache/invalidation/tags.md).
