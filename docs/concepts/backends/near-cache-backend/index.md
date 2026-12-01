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
time    your code                     @cache            Redis              database
            |                           |                 |                   |
0 s         |--- get_price("Kettle") -->|------ GET ----->|                   |
            |                           |<--- nothing ----|                   |
            |                           |-------------- SELECT -------------->|
            |<----------- 40 -----------|<---------------- 40 ----------------|
            |                           |                 |                   |
1 s         |--- get_price("Kettle") -->|------ GET ----->|                   |
            |<----------- 40 -----------|<------ 40 ------|                   |
            |                      a copy of 40           |                   |
            |                           |                 |                   |
2 s         |--- get_price("Kettle") -->|                 |                   |
            |<----------- 40 -----------|                 |                   |
            |                           |                 |                   |
6 s     ============================ local_ttl=5 ends =============================
            |                           |                 |                   |
8 s         |--- get_price("Kettle") -->|------ GET ----->|                   |
            |<----------- 40 -----------|<------ 40 ------|                   |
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

### `local` and `shared`

1. A read looks in local memory first. If there's a copy, you get it right away.
2. If there's no copy, the read goes to the shared backend, and the value is copied to local memory
   for `local_ttl` seconds. The limits of `local` cap the number of copies:
   `MemoryBackend(max_entries=...)`, `1000` by default.
3. A write goes to the shared backend and drops this process's copy of the key, so the next read
   here gets the new value.
4. Other processes still have their copies. Without a bus, each keeps returning its copy for up to
   `local_ttl`: that's how stale a near cache can get. With a bus, they hear about the write right
   away.

### `local_ttl`

When another process writes a key and no bus tells you, your copy can still be returned for
[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

### `invalidation`

[`invalidation`][pashe.backends.NearCacheBackend(invalidation)] takes an
[`Invalidation`][pashe.options.Invalidation]: how the near caches of every process tell each other "these keys
changed". Only key names travel, never values. A near cache starts listening with its first copy. When a process hears
about a key, it drops its copy, so its next read goes to the shared backend.

Without one, the default, a copy answers for up to `local_ttl` after another process changed it. With one, `local_ttl`
only bounds how long a lost message may matter, so minutes do: a longer `local_ttl` means fewer reads of Redis.

#### `bus`

[`bus`][pashe.options.Invalidation(bus)] carries the keys. Over Redis take
[`RedisPubSubBus`](redis-pubsub-bus.md), over Postgres [`PostgresBus`](postgres-bus.md), over NATS
[`AsyncNATSBus`](nats-bus.md); for another transport, write [a bus of your own](invalidation-bus.md).

#### `resubscribe`

A near cache that lost its bus drops every copy, reads the shared backend, and subscribes again after a wait.
[`resubscribe`][pashe.options.Invalidation(resubscribe)] is that wait, a [`Backoff`][pashe.options.Backoff]: twice as
long after each failure in a row, from 1 to 30 seconds by default. A shorter wait brings the copies back sooner; a
longer one spares a server that is down.

```python
from redis import Redis

from pashe.contrib.redis import RedisPubSubBus
from pashe.options import Backoff, Invalidation

client = Redis.from_url("redis://localhost:6379")
invalidation = Invalidation(RedisPubSubBus(client), resubscribe=Backoff(first=0.5, longest=10))
```

### `hooks`

[`NearCacheBackend`][pashe.backends.NearCacheBackend(hooks)] tells its hooks of its reads.
A near cache answers some reads from memory and sends the rest to the shared backend. Its hooks
tell you how many went each way.

=== "Sync"

    ```python hl_lines="15 17"
    --8<-- "backends/near_cache_hooks_sync.py"
    ```

=== "Async"

    ```python hl_lines="15 17"
    --8<-- "backends/near_cache_hooks_async.py"
    ```

Pass the cache's hooks to [`hooks`][pashe.backends.NearCacheBackend(hooks)], such as the metrics
from `pashe.contrib.opentelemetry`. A near cache with no hooks tells you nothing.

#### `on_near_flush`

A near cache drops every copy when it starts listening to its bus, and again whenever bus messages
may have been lost. Each time, it calls [`on_near_flush`][pashe.hooks.Hook.on_near_flush].

#### `Operation.LISTEN`

If an error other than a lost connection happens while the near cache follows its bus, such as a
`NOPERM` of Redis or a bug of your own bus, the near cache calls `on_error` with
[`Operation.LISTEN`][pashe.hooks.Operation], drops every copy, as one may be stale, and calls `on_near_flush`. A lost
connection isn't told: the near cache drops every copy and subscribes again. A hook that raises while the
near cache drops its copies is a bug of the hook: following the bus stops, and closing the near
cache raises the error.

## Whether to take one

| You have | Take | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | [`local` and `shared`](#local-and-shared) |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [`invalidation`](#invalidation) |
| a near cache over Postgres | `PostgresBus` | [`PostgresBus`](postgres-bus.md) |
| a near cache over memcached, and NATS | `AsyncNATSBus` | [`AsyncNATSBus`](nats-bus.md) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [`delivery`](redis-pubsub-bus.md#delivery) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [`publish`](redis-pubsub-bus.md#publish) |
| one process, or copies that may live out `local_ttl` | no `invalidation`, the default | [`local_ttl`](#local_ttl) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [RedisBackend](../redis-backend.md) |
