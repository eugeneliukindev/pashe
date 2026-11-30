# NearCacheBackend

A few hot keys can send most of your reads to one Redis node. A near cache,
[`NearCacheBackend`][pashe.backends.NearCacheBackend], keeps copies of hot keys in each process's
memory, in front of a shared backend such as Redis. Reading a copy never leaves the process. Hot
keys stop loading one Redis node, and reads keep working for a while when Redis is slow.

!!! abstract "API Reference"

    [`NearCacheBackend`][pashe.backends.NearCacheBackend]

Each process has its own copies. The bus tells every process that uses the shared backend when to
drop them: see [Where each feature works](../../operations/choosing.md#where-each-feature-works).

## Whether to take one

| You have | Take | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | [`local` and `shared`](#local-and-shared) |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [`bus`](bus.md) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [`delivery`](buses/redis.md#delivery) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [Writes past pashe](buses/redis.md#writes-past-pashe) |
| one process, or copies that may live out `local_ttl` | `NoOpBus`, the default | [`local_ttl`](local-ttl.md) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [RedisBackend](../redis/index.md) |

## `local` and `shared`

Without a near cache, every read of a hot key goes to the same Redis node. With one, a copy in
the process's memory answers the read right there. [`local`][pashe.backends.NearCacheBackend(local)]
is a `MemoryBackend`, [`shared`][pashe.backends.NearCacheBackend(shared)] any other, and
`AsyncNearCacheBackend` is the async side.

=== "Sync"

    ```python hl_lines="33 38"
    --8<-- "backends/near_cache_sync.py"


    --8<-- "backends/near_cache_sync.use"
    ```

=== "Async"

    ```python hl_lines="35 40"
    --8<-- "backends/near_cache_async.py"


    --8<-- "backends/near_cache_async.use"
    ```

```text title="Who is asked"
0 s   MISS   you ---> copy ---> Redis ---> database    40, kept in Redis
1 s   HIT    you ---> copy ---> Redis                  40, now copied here
2 s   HIT    you ---> copy                             40
8 s   HIT    you ---> copy ---> Redis                  40, the copy ended
```

### Reads and writes

1. A read looks in local memory first. If there's a copy, you get it right away.
2. If there's no copy, the read goes to the shared backend, and the value is copied to local memory
   for `local_ttl` seconds. The limits of `local` cap the number of copies:
   `MemoryBackend(max_entries=...)`, `1000` by default.
3. A write goes to the shared backend and drops this process's copy of the key, so the next read
   here gets the new value.
4. Other processes still have their copies. Without a bus, each keeps returning its copy for up to
   `local_ttl`: that's how stale a near cache can get. With a bus, they hear about the write right
   away.

## `hooks`

A near cache takes [`hooks`][pashe.backends.NearCacheBackend(hooks)] of its own, as a backend isn't a cache:
see [Near cache](../../hooks/near-cache.md).
