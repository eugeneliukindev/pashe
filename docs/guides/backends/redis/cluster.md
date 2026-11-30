# Cluster

Pass the same backend a cluster client. You give the client one node, and it finds the others.

!!! abstract "API Reference"

    [`RedisBackend`][pashe.contrib.redis.RedisBackend]

=== "Sync"

    ```python
    --8<-- "backends/cluster_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/cluster_async.py"
    ```

pashe needs no atomicity across keys, so tags, batches, locks, rate limits and a near cache with
`RedisPubSubBus` work the same as on one node.

## Commands

1. A command for one key goes to the node that owns the key's slot.
2. A cached call reads its entry and the versions of its tags with one `MGET` per node they live on.
3. A batch writes with one pipeline per node.
