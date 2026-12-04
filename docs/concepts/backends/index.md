# Backends

```python
from pashe.backends import MemcachedBackend, MemoryBackend, NearCacheBackend, SQLiteBackend
from pashe.contrib.psycopg import PsycopgBackend
from pashe.contrib.redis import RedisBackend
```

[`Backend`][pashe.backends.Backend] is where entries live.
A backend stores bytes. The cache encodes values with its codec. It stores its own keys, for tags,
locks and rate limits, under `prefix + "__"`.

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

        ```python hl_lines="4-5 27 30"
        --8<-- "backends/shared_memory_sync.py"

        --8<-- "backends/shared_memory_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-7 30 33"
        --8<-- "backends/shared_memory_async.py"

        --8<-- "backends/shared_memory_async.use"
        ```

=== "SQLiteBackend"

    === "Sync"

        ```python hl_lines="4-5 27 30"
        --8<-- "backends/shared_sqlite_sync.py"

        --8<-- "backends/shared_sqlite_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-7 30 33"
        --8<-- "backends/shared_sqlite_async.py"

        --8<-- "backends/shared_sqlite_async.use"
        ```

=== "RedisBackend"

    === "Sync"

        ```python hl_lines="6-7 29 32"
        --8<-- "backends/shared_redis_sync.py"

        --8<-- "backends/shared_redis_sync.use"
        ```

    === "Async"

        ```python hl_lines="7-8 31-33 36"
        --8<-- "backends/shared_redis_async.py"

        --8<-- "backends/shared_redis_async.use"
        ```

!!! failure "Don't: keep a service of several processes in MemoryBackend"

    Each process has its memory, and an invalidation reaches its own alone.

    ```python hl_lines="1-2 15-16"
    --8<-- "mistakes/memory_across_processes_wrong.py"

    --8<-- "mistakes/memory_across_processes_wrong.use"
    ```

!!! success "Do: share a backend between the processes"

    ```python hl_lines="4-5 19-20"
    --8<-- "mistakes/memory_across_processes_right.py"

    --8<-- "mistakes/memory_across_processes_right.use"
    ```

## Four kinds of memory

They sound alike, and do different jobs:

| What | It stores | For how long | Use it when |
| --- | --- | --- | --- |
| [`MemoryBackend`](memory-backend.md) | the entries of a cache, in one process | their TTL | you have one process, or tests |
| [`NearCacheBackend`](near-cache-backend/index.md) | copies of entries that live in Redis | seconds, or until the bus drops them | a few keys get most of the reads |
| [`Fallback`](../cache/fallback.md) | results loaded while Redis is down | up to 30 seconds by default | an outage of Redis mustn't flood the source |
| [`pashe.memo()`](../memo.md) | the answers of one request | the block | one request reads a key several times |

## Supported servers

- **Redis**, one node, replicas or Sentinel: `RedisBackend`, on Redis 6.2, 7.4 and 8.
- **Valkey**: `RedisBackend`, the same protocol, on Valkey 7.2, 8 and 9.
- **Dragonfly**: `RedisBackend`, with `RedisPubSubBus` for a near cache.
- **KeyDB**: `RedisBackend`, on KeyDB 6.3.4, not checked with every release.
- **Garnet**: `RedisBackend`, started with `--lua --lua-transaction-mode`, with `RedisPubSubBus` for a near cache, on
  Garnet 2.2.14, not checked with every release. An `incr` past 2^63 raises `EntryTypeError` instead of
  `OverflowError`.
- **Redis Cluster**: `RedisBackend` over a `RedisCluster` client, with `RedisPubSubBus` for a near cache. It works over
  a cluster of Valkey, KeyDB or Garnet and the emulated cluster of Dragonfly too. `AsyncRedisPubSubBus` refuses an
  async client of redis-py before 8, which has no pub/sub.
- **Postgres** 14 or later: `PsycopgBackend` of `pashe.contrib.psycopg`, or `AsyncpgBackend` of
  `pashe.contrib.asyncpg`, with `PsycopgBus` for a near cache.
- **NATS**: `AsyncNATSBus`, the bus of a near cache.
- **SQLite**: `SQLiteBackend`, with `sqlite3` of the standard library.
- **Memcached** 1.6.13 or later: `MemcachedBackend`, over memcached's meta commands, with no bus for a near cache.

!!! warning "Garnet: both options, or two callers hold one lock"

    Locks and rate limits run scripts. Without `--lua` Garnet runs none. With `--lua` alone it runs
    two scripts of one key at once, so a lock may have two holders and a limit lets more calls
    through, and no error tells you. `--lua-transaction-mode` runs them one at a time.

## Choosing a backend

- One process, or tests: [`MemoryBackend`](memory-backend.md).
- Several processes on one machine and no Redis, or entries that outlive a restart:
  [`SQLiteBackend`](sqlite-backend.md).
- Several processes or machines: [`RedisBackend`](redis-backend.md).
- Several processes or machines, and a memcached already running: [`MemcachedBackend`](memcached-backend.md). Put
  locks and rate limits on Redis if memcached [runs full](memcached-backend.md#how-it-works).
- Several processes or machines, Postgres and no Redis: [`PsycopgBackend`](postgres-backend.md).
- Hot keys read by every request: a [`NearCacheBackend`](near-cache-backend/index.md) in front of one of these.
- A store none of these speaks to: [your own](backend.md).

!!! tip "Give a shared backend a fallback"

    With `fallback=Fallback(MemoryBackend())`, a backend that is down doesn't send every call to the source: see
    [Fallback](../cache/fallback.md).
