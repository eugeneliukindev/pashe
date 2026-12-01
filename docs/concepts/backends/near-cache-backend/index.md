# NearCacheBackend

```python
from pashe.backends import AsyncNearCacheBackend, NearCacheBackend
```

[`NearCacheBackend`][pashe.backends.NearCacheBackend] keeps copies of hot keys in the memory of each process.

## Basic usage

A few hot keys can send most of your reads to one Redis node. Put a small memory in front of it:

=== "Sync"

    ```python
    backend = NearCacheBackend(
        MemoryBackend(max_entries=1000),  # the copies of this process
        RedisBackend(Redis.from_url("redis://localhost:6379")),  # the entries of every process
    )
    cache = Cache(backend)
    ```

=== "Async"

    ```python
    backend = AsyncNearCacheBackend(
        AsyncMemoryBackend(max_entries=1000),  # the copies of this process
        AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379")),  # the entries of every process
    )
    cache = AsyncCache(backend)
    ```

Functions are cached as over any backend. A call that finds a copy never leaves the process:

```text title="Timeline"
who        request 1     request 2     request 3     request 4
copy       empty         empty         40            ended
Redis      empty         40                          40
SQL        SELECT
result     MISS 40       HIT 40        HIT 40        HIT 40
-----------+-------------+-------------+-------------+-------------> s
           0             1             2             8
```

??? example "The whole example"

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

Hot keys stop loading one Redis node, and reads keep working for a while when Redis is slow.

## Parameters

| Name | What it is |
| --- | --- |
| [`local`](#local-and-shared) | the copies of this process: a `MemoryBackend` |
| [`shared`](#local-and-shared) | the entries of every process: any other backend |
| [`local_ttl`](#local_ttl) | how long a copy answers |
| [`bus`](#bus) | tells other processes what changed |
| [`hooks`](../../hook.md#of-a-near-cache) | hear of reads and flushes |

## `local` and `shared`

1. A read looks in local memory first. If there's a copy, you get it right away.
2. If there's no copy, the read goes to the shared backend, and the value is copied to local memory
   for `local_ttl` seconds. The limits of `local` cap the number of copies:
   `MemoryBackend(max_entries=...)`, `1000` by default.
3. A write goes to the shared backend and drops this process's copy of the key, so the next read
   here gets the new value.
4. Other processes still have their copies. Without a bus, each keeps returning its copy for up to
   `local_ttl`: that's how stale a near cache can get. With a bus, they hear about the write right
   away.

## `local_ttl`

When another process writes a key and no bus tells you, your copy can still be returned for
[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

## `bus`

A [`bus`][pashe.backends.NearCacheBackend(bus)] carries "these keys changed" between the near
caches in every process. Only key names travel, never values. A near cache starts listening to its
bus on its first read. When a process hears about a key, it drops its copy, so its next read goes
to the shared backend.

Without one, a copy answers for up to `local_ttl` after another process changed it. Over Redis take
[`RedisPubSubBus`](redis-pubsub-bus.md); for another transport, write [a bus of your own](custom-bus.md).

## Whether to take one

| You have | Take | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | [`local` and `shared`](#local-and-shared) |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [`bus`](#bus) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [`delivery`](redis-pubsub-bus.md#delivery) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [`publish`](redis-pubsub-bus.md#publish) |
| one process, or copies that may live out `local_ttl` | `NoOpBus`, the default | [`local_ttl`](#local_ttl) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [RedisBackend](../redis-backend.md) |
