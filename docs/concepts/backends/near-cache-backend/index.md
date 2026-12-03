# NearCacheBackend

```python
from pashe.backends import AsyncNearCacheBackend, NearCacheBackend
```

A few hot keys can send most of your reads to one Redis node.
[`NearCacheBackend`][pashe.backends.NearCacheBackend] stores copies of hot keys in the memory of each process.

## Basic usage

Put a small memory in front of Redis:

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

## How it works

Each process keeps copies of what it read, and a bus tells the others which keys it wrote:

```mermaid
flowchart LR
    subgraph one[process 1]
        copies1[copies in memory]
    end
    subgraph two[process 2]
        copies2[copies in memory]
    end
    copies1 <--> redis[(Redis: every entry)]
    copies2 <--> redis
    one -- "keys written" --> bus{{bus}} -- "drop those copies" --> two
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

        ```python hl_lines="7 31-33 38"
        --8<-- "backends/near_cache_sync.py"

        --8<-- "backends/near_cache_sync.use"
        ```

    === "Async"

        ```python hl_lines="8 33-35 40"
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
   `local_ttl`: that's how stale a near cache can get. With a `bus`, they drop them right
   away.

### `local_ttl`

When another process writes a key and no `bus` tells you, your copy can still be returned for
[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

### `bus`

Without one, the default, a copy answers for up to `local_ttl` after another process changed its key. With a
[`bus`][pashe.backends.NearCacheBackend(bus)] each process hears of the change at once: see
[Invalidation](invalidation/index.md). Only key names travel, never values. A process then has copies only while it is
subscribed, so `local_ttl` only bounds how long a lost message matters, and may be minutes. Which bus: see
[Choosing a bus](invalidation/index.md#choosing-a-bus).

### `resubscribe`

A near cache that lost its bus reads the shared backend, and subscribes again after a wait:
[`resubscribe`][pashe.backends.NearCacheBackend(resubscribe)], a [`Backoff`][pashe.options.Backoff], twice as long after
each failure in a row:

```python
from pashe.options import Backoff

backend = NearCacheBackend(
    MemoryBackend(),
    RedisBackend(client),
    bus=RedisPubSubBus(client),
    resubscribe=Backoff(first=0.5, longest=10),
)
```

#### `first`

[`first`][pashe.options.Backoff(first)] is the wait after one failure, 1 second by default. A shorter one brings the
copies back sooner.

#### `longest`

[`longest`][pashe.options.Backoff(longest)] is where the wait stops growing, 30 seconds by default. A longer one
spares a server that is down from every process at once.

### `hooks`

[`NearCacheBackend`][pashe.backends.NearCacheBackend(hooks)] tells its hooks of its reads.
A near cache answers some reads from memory and sends the rest to the shared backend. Its hooks
tell you how many went each way.

=== "Sync"

    ```python hl_lines="4 14 16"
    --8<-- "backends/near_cache_hooks_sync.py"
    ```

=== "Async"

    ```python hl_lines="4 14 16"
    --8<-- "backends/near_cache_hooks_async.py"
    ```

Pass the cache's hooks to [`hooks`][pashe.backends.NearCacheBackend(hooks)], such as the metrics
from `pashe.contrib.opentelemetry`. A near cache with no hooks tells you nothing.

#### `on_near_clear`

A near cache drops every copy each time it subscribes to its bus, and whenever bus messages
may have been lost. Each time, it calls [`on_near_clear`][pashe.hooks.Hook.on_near_clear].

#### `Operation.SUBSCRIBE`

When the subscription to the bus fails, the near cache calls `on_error` with
[`Operation.SUBSCRIBE`][pashe.hooks.Operation], and subscribes again after a wait. A `BackendError` is a lost connection;
any other error, such as a `NOPERM` of Redis, is for you to fix. Until it is subscribed again, every read goes to the
shared backend.

## Locks and rate limits

No one needs a copy of a lock or a count, and each write of one through a near cache would be a message to every
process. So [`Locks`](../../locks.md), a [`RateLimiter`](../../rate-limiter/index.md) and the locks of the cache's own
loads go past the copies, straight to the shared backend: give them the near cache, as the cache.

```python
backend = NearCacheBackend(MemoryBackend(), RedisBackend(client), bus=RedisPubSubBus(client))
cache = Cache(backend)
limiter = RateLimiter(backend)  # counts in Redis, never in a copy
locks = Locks(backend)
```

## Do you need one?

| You have | Use | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | [`local` and `shared`](#local-and-shared) |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [`RedisPubSubBus`](invalidation/redis-pubsub-bus.md) |
| a near cache over Postgres | `PsycopgBus` | [`PsycopgBus`](invalidation/postgres-bus.md) |
| a near cache over memcached, and NATS | `AsyncNATSBus` | [`AsyncNATSBus`](invalidation/nats-bus.md) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [`delivery`](invalidation/redis-pubsub-bus.md#delivery) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [`publish`](invalidation/redis-pubsub-bus.md#publish) |
| one process, or copies that may live out `local_ttl` | no `bus`, the default | [`local_ttl`](#local_ttl) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [RedisBackend](../redis-backend.md) |
