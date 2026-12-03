# Backends

```python
from pashe.backends import MemcachedBackend, MemoryBackend, NearCacheBackend, SQLiteBackend
from pashe.contrib.psycopg import PsycopgBackend
from pashe.contrib.redis import RedisBackend
```

[`Backend`][pashe.backends.Backend] is where entries live.
A backend stores bytes. The cache encodes values with its codec. It stores its own keys, for tags,
locks and rate limits, under `prefix + "__"`.

## Choosing a backend

| You have | Use |
| --- | --- |
| one process, or tests | [`MemoryBackend`](memory-backend.md) |
| several processes on one machine and no Redis, or entries that outlive a restart | [`SQLiteBackend`](sqlite-backend.md) |
| several processes or machines | [`RedisBackend`](redis-backend.md), with `fallback=Fallback(MemoryBackend())`, so a failing Redis doesn't send every call to the source |
| several processes or machines, and a memcached already running | [`MemcachedBackend`](memcached-backend.md), with the same fallback; put locks and rate limits on Redis if memcached runs full |
| several processes or machines, Postgres and no Redis | [`PsycopgBackend`](postgres-backend.md) |
| hot keys read by every request | [`NearCacheBackend`](near-cache-backend/index.md) in front of Redis |
| a near cache | [`RedisPubSubBus`](near-cache-backend/invalidation/redis-pubsub-bus.md); a service that writes past pashe publishes what it wrote |
| sync code and Redis 6 or later | the client-side cache of redis-py, see [`RedisBackend`](redis-backend.md) |
| a store none of these speaks to | [your own](backend.md) |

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

!!! failure "Don't: keep a service of several processes in MemoryBackend"

    Each process has its memory, and an invalidation reaches its own alone.

    ```python hl_lines="15 16"
    --8<-- "mistakes/memory_across_processes_wrong.py"

    --8<-- "mistakes/memory_across_processes_wrong.use"
    ```

!!! success "Do: share a backend between the processes"

    ```python hl_lines="19 20"
    --8<-- "mistakes/memory_across_processes_right.py"

    --8<-- "mistakes/memory_across_processes_right.use"
    ```

## Four kinds of memory

They sound alike, and do different jobs:

| What | It stores | For how long | Take it when |
| --- | --- | --- | --- |
| [`MemoryBackend`](memory-backend.md) | the entries of a cache, in one process | their TTL | you have one process, or tests |
| [`NearCacheBackend`](near-cache-backend/index.md) | copies of entries that live in Redis | seconds, or until the bus drops them | a few keys get most of the reads |
| [`Fallback`](../cache/fallback.md) | results loaded while Redis is down | up to 30 seconds by default | an outage of Redis mustn't flood the source |
| [`pashe.memo()`](../memo.md) | the answers of one request | the block | one request reads a key several times |

## Supported servers

| Server | Supported | Notes |
| --- | --- | --- |
| Redis, one node, replicas, Sentinel | yes | `RedisBackend`; Redis 6.2, 7.4 and 8 |
| Valkey | yes | `RedisBackend`, the same protocol; Valkey 7.2, 8 and 9 |
| Dragonfly | yes, with `RedisPubSubBus` for a near cache | `RedisBackend` |
| KeyDB | yes | `RedisBackend`; KeyDB 6.3.4, not checked with every release |
| Garnet | yes, started with `--lua --lua-transaction-mode`, and with `RedisPubSubBus` for a near cache | `RedisBackend`; see the warning below; an `incr` past 2^63 raises `EntryTypeError` instead of `OverflowError`; Garnet 2.2.14, not checked with every release |
| Redis Cluster | yes, with `RedisPubSubBus` for a near cache | `RedisBackend` over a `RedisCluster` client, also over a cluster of Valkey, KeyDB or Garnet and the emulated cluster of Dragonfly; `AsyncRedisPubSubBus` refuses an async one of redis-py before 8, which has no pub/sub |
| Postgres | yes, 14 or later, with `PsycopgBus` for a near cache | `PsycopgBackend` of `pashe.contrib.psycopg`, or `AsyncPsycopgBackend` of `pashe.contrib.asyncpg`; a crash empties its table |
| NATS | yes, as the bus of a near cache | `AsyncNATSBus` |
| SQLite | yes | `SQLiteBackend`, with `sqlite3` of the standard library |
| Memcached | yes, 1.6.13 or later | `MemcachedBackend`, over memcached's meta commands; no bus for a near cache, and a full memcached drops locks and rate limit counts as it drops entries |

!!! warning "Garnet: both options, or two callers hold one lock"

    Locks and rate limits run scripts. Without `--lua` Garnet runs none. With `--lua` alone it runs
    two scripts of one key at once, so a lock may have two holders and a limit lets more calls
    through, and no error tells you. `--lua-transaction-mode` runs them one at a time.
