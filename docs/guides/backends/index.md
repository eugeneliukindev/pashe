# Backends

A backend stores bytes. The cache encodes values with its codec. It keeps its own keys, for tags,
locks and rate limits, under `prefix + "__"`.

!!! abstract "API Reference"

    [`Backend`][pashe.backends.Backend] -
    [`MemoryBackend`][pashe.backends.MemoryBackend] -
    [`SQLiteBackend`][pashe.backends.SQLiteBackend] -
    [`RedisBackend`][pashe.contrib.redis.RedisBackend] -
    [`MemcachedBackend`][pashe.backends.MemcachedBackend] -
    [`NearCacheBackend`][pashe.backends.NearCacheBackend]

## Which backend to take

| You have | Take |
| --- | --- |
| one process, or tests | [`MemoryBackend`][pashe.backends.MemoryBackend] |
| several processes on one machine and no Redis, or entries that outlive a restart | [`SQLiteBackend`](sqlite.md) |
| several processes or machines | [`RedisBackend`][pashe.contrib.redis.RedisBackend], with `fallback=Fallback(MemoryBackend())`, so a failing Redis doesn't send every call to the source |
| several processes or machines, and a memcached already running | [`MemcachedBackend`](memcached.md), with the same fallback; keep locks and rate limits on Redis if memcached runs full |
| hot keys read by every request | [`NearCacheBackend`][pashe.backends.NearCacheBackend] in front of Redis |
| a near cache | [`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus]; a service that writes past pashe publishes what it wrote |
| sync code and Redis 6 or later | the client-side cache of redis-py, see [`RedisBackend`](redis/index.md) |

## Which processes share it

One program over three backends: the line that makes the cache differs, and nothing else. Under each call stands
what the cache answered, `HIT` or `MISS`, and the query, if one reached the database.

| | `MemoryBackend` | `SQLiteBackend` | `RedisBackend` |
| --- | --- | --- | --- |
| another process | asks the database | answered from the cache | answered from the cache |
| after a restart | asks the database | answered from the cache | answered from the cache |
| another machine | asks the database | asks the database | answered from the cache |

=== "MemoryBackend"

    === "Sync"

        ```python hl_lines="30"
        --8<-- "backends/shared_memory_sync.py"


        --8<-- "backends/shared_memory_sync.use"
        ```

    === "Async"

        ```python hl_lines="33"
        --8<-- "backends/shared_memory_async.py"


        --8<-- "backends/shared_memory_async.use"
        ```

=== "SQLiteBackend"

    === "Sync"

        ```python hl_lines="30"
        --8<-- "backends/shared_sqlite_sync.py"


        --8<-- "backends/shared_sqlite_sync.use"
        ```

    === "Async"

        ```python hl_lines="33"
        --8<-- "backends/shared_sqlite_async.py"


        --8<-- "backends/shared_sqlite_async.use"
        ```

=== "RedisBackend"

    === "Sync"

        ```python hl_lines="32"
        --8<-- "backends/shared_redis_sync.py"


        --8<-- "backends/shared_redis_sync.use"
        ```

    === "Async"

        ```python hl_lines="36"
        --8<-- "backends/shared_redis_async.py"


        --8<-- "backends/shared_redis_async.use"
        ```

## Four kinds of memory

They sound alike, and do different jobs:

| What | It keeps | For how long | Take it when |
| --- | --- | --- | --- |
| [`MemoryBackend`](memory.md) | the entries of a cache, in one process | their TTL | you have one process, or tests |
| [`NearCacheBackend`](near-cache/index.md) | copies of entries that live in Redis | seconds, or until the bus drops them | a few keys get most of the reads |
| [`Fallback`](../cache/fallback.md) | results loaded while Redis is down | up to 30 seconds by default | an outage of Redis mustn't flood the source |
| [`pashe.memo()`](../cache/memo.md) | the answers of one request | the block | one request reads a key several times |

## Supported servers

| Server | Supported | Notes |
| --- | --- | --- |
| Redis, one node, replicas, Sentinel | yes | `RedisBackend` |
| Valkey | yes | `RedisBackend`, the same protocol; Valkey 7.2, 8 and 9 |
| Dragonfly | yes, with `RedisPubSubBus` for a near cache | `RedisBackend` |
| KeyDB | yes | `RedisBackend`; KeyDB 6.3.4, not checked with every release |
| Garnet | yes, started with `--lua --lua-transaction-mode`, and with `RedisPubSubBus` for a near cache | `RedisBackend`; see the warning below; an `incr` past 2^63 raises `WrongTypeError` instead of `OverflowError`; Garnet 2.2.14, not checked with every release |
| Redis Cluster | yes, with `RedisPubSubBus` for a near cache | `RedisBackend` over a `RedisCluster` client; `AsyncRedisPubSubBus` refuses an async one of redis-py before 8, which has no pub/sub |
| SQLite | yes | `SQLiteBackend`, with `sqlite3` of the standard library |
| Memcached | yes, 1.6.13 or later | `MemcachedBackend`, over memcached's meta commands; no bus for a near cache, and a full memcached drops locks and rate limit counts as it drops entries |

!!! warning "Garnet: both options, or two callers hold one lock"

    Locks and rate limits run scripts. Without `--lua` Garnet runs none. With `--lua` alone it runs
    two scripts of one key at once, so a lock may have two holders and a limit lets more calls
    through, and no error tells you. `--lua-transaction-mode` runs them one at a time.
