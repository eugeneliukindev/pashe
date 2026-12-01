# Keep hot keys in memory

A few keys get most of the reads, and each read is a round trip to Redis.

## Copies in each process

Each worker keeps hot entries in its own memory for five seconds. A write drops the copies of the others:

1. A worker looks in its own memory, then in Redis, then runs the function.
2. A write through pashe drops the copies of the other workers, over the bus.
3. While Redis is down, the fallback answers.

=== "Sync"

    ```python hl_lines="40 41 42 44 48 56"
    --8<-- "shop/production_sync.py"

    --8<-- "shop/production_sync.use"
    ```

=== "Async"

    ```python hl_lines="42 43 44 46 50 58"
    --8<-- "shop/production_async.py"

    --8<-- "shop/production_async.use"
    ```

See [NearCacheBackend](../concepts/backends/near-cache-backend/index.md) and [Fallback](../concepts/cache/fallback.md).
