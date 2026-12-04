# Show a change at once

You change a price, and the product page and every list of its category must show it.

## Write, then invalidate what depends on it

Tag a result with what it depends on. After the write, set the one you know and invalidate the rest:

=== "Sync"

    ```python hl_lines="6-7 29 32 38 46-47"
    --8<-- "shop/data_changes_sync.py"

    --8<-- "shop/data_changes_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-8 31-33 36 42 50-51"
    --8<-- "shop/data_changes_async.py"

    --8<-- "shop/data_changes_async.use"
    ```

## What happens

1. `set` stores the new price, so the next call needs no query.
2. `invalidate_tags` makes every list of the category a miss, in one call to the backend.

!!! warning "Invalidate after the commit"

    A read between the invalidation and the commit would store the old price again.

See [`@cache`](../concepts/cache/cached.md#how-it-works) and [tags](../concepts/cache/tags.md#basic-usage).
