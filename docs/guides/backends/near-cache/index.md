# NearCacheBackend

[`NearCacheBackend`][pashe.backends.NearCacheBackend] keeps copies of hot keys in the memory of each process.
A few hot keys can send most of your reads to one Redis node. A near cache
stands in front of a shared backend, such as Redis. Reading a copy never leaves the process. Hot
keys stop loading one Redis node, and reads keep working for a while when Redis is slow.

Each process has its own copies. The bus tells every process that uses the shared backend when to
drop them: see [Where each feature works](../../operations/choosing.md#where-each-feature-works).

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

## Whether to take one

| You have | Take | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | [`local` and `shared`](#local) |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [`bus`](#bus) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [`delivery`](buses/redis.md#delivery) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [Writes past pashe](buses/redis.md#writes-past-pashe) |
| one process, or copies that may live out `local_ttl` | `NoOpBus`, the default | [`local_ttl`](#local_ttl) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [RedisBackend](../redis.md) |

## How it works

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

## Parameters

### `local`

[`local`][pashe.backends.NearCacheBackend(local)] keeps the copies of this process: a `MemoryBackend`, or an
`AsyncMemoryBackend` for `AsyncNearCacheBackend`. Its limits cap how many there are.

### `shared`

[`shared`][pashe.backends.NearCacheBackend(shared)] keeps the entries of every process: any other backend.

### `local_ttl`

When another process writes a key and no bus tells you, your copy can still be returned for
[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

### `bus`

A [`bus`][pashe.backends.NearCacheBackend(bus)] carries "these keys changed" between the near
caches in every process. Only key names travel, never values. A near cache starts listening to its
bus on its first read. When a process hears about a key, it drops its copy, so its next read goes
to the shared backend.

1. A process writes a key, and its near cache publishes the key on the bus.
2. Redis passes the message to every process that listens.
3. Each drops its copy of that key, and its next read goes to Redis.

Another process changes a price that you have a copy of:

=== "With RedisPubSubBus"

    Your copy goes at once.

    === "Sync"

        ```python hl_lines="38 43 51"
        --8<-- "backends/pubsub_bus_sync.py"

        --8<-- "backends/pubsub_bus_sync.use"
        ```

    === "Async"

        ```python hl_lines="40 45 53"
        --8<-- "backends/pubsub_bus_async.py"

        --8<-- "backends/pubsub_bus_async.use"
        ```

    ```text title="Who is asked"
    process 1   HIT    you ---> copy                             40
    process 2          set_price("Kettle", 45)                   gone from Redis
                       bus ...> copy                             gone from process 1
    process 1   MISS   you ---> copy ---> Redis ---> database    45
    ```

=== "Without a bus"

    You see the old price until the copy ends.

    === "Sync"

        ```python hl_lines="37 42 50"
        --8<-- "backends/near_cache_local_ttl_sync.py"

        --8<-- "backends/near_cache_local_ttl_sync.use"
        ```

    === "Async"

        ```python hl_lines="39 44 52"
        --8<-- "backends/near_cache_local_ttl_async.py"

        --8<-- "backends/near_cache_local_ttl_async.use"
        ```

    ```text title="Who is asked"
    process 1   HIT    you ---> copy                             40
    process 2          set_price("Kettle", 45)                   gone from Redis
    process 1   HIT    you ---> copy                             40, the old one
    process 1   MISS   you ---> copy ---> Redis ---> database    45, the copy ended
    ```

[Buses](buses/index.md) tells which there are, and how each works.

### `hooks`

A near cache takes [`hooks`][pashe.backends.NearCacheBackend(hooks)] of its own, as a backend isn't a cache:
see [Near cache](../../hooks/near-cache.md).
