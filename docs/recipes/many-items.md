# Load many items

A page shows fifty prices, and fifty cached calls would be fifty round trips.

## One read, one query

A batch reads every item in one call to the backend, and queries only the missing ones:

=== "Sync"

    ```python hl_lines="27"
    --8<-- "shop/feed_sync.py"


    --8<-- "shop/feed_sync.use"
    ```

=== "Async"

    ```python hl_lines="31"
    --8<-- "shop/feed_async.py"


    --8<-- "shop/feed_async.use"
    ```

See [batch](../guides/cache/batch.md).
