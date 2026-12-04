# Near cache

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

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    participant code as your code
    participant cache@{ "type": "collections" }
    participant redis@{ "type": "database", "alias": "Redis" }
    participant db@{ "type": "database", "alias": "database" }
    code->>cache: get_price("Kettle")
    cache->>redis: GET
    redis-->>cache: nothing
    cache->>db: SELECT
    db-->>cache: 40
    cache-->>code: 40
    code->>cache: 1 s, get_price("Kettle")
    cache->>redis: GET
    redis-->>cache: 40
    cache-->>code: 40
    Note over cache: a copy of 40
    code->>cache: 2 s, get_price("Kettle")
    cache-->>code: 40
    Note over code,db: 6 s, local_ttl=5 ends
    code->>cache: 8 s, get_price("Kettle")
    cache->>redis: GET
    redis-->>cache: 40
    cache-->>code: 40
```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="6-8 30-35 38"
        --8<-- "backends/near_cache_sync.py"

        --8<-- "backends/near_cache_sync.use"
        ```

    === "Async"

        ```python hl_lines="7-9 32-37 40"
        --8<-- "backends/near_cache_async.py"

        --8<-- "backends/near_cache_async.use"
        ```

Hot keys stop loading one Redis node, and reads keep working for a while when Redis is slow.

### Reads and writes

1. A read looks in local memory first. If there's a copy, you get it right away.
2. If there's no copy, the read goes to the shared backend, and the value is copied to local memory
   for `local_ttl` seconds. The limits of [`local`][pashe.backends.NearCacheBackend(local)] cap the number of copies:
   `MemoryBackend(max_entries=...)`, `1000` by default.
3. A write goes to the shared backend and drops this process's copy of the key, so the next read
   here gets the new value.
4. Other processes still have their copies. Without a bus, each keeps returning its copy for up to
   `local_ttl`. With a `bus`, they drop them right away.

## Bound how stale a copy gets

[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default, is how long a copy answers. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

!!! warning "Without a bus, a copy outlives a write of another process"

    Process 2 writes a key, and process 1 keeps answering its old copy until `local_ttl` ends.

## Keep copies coherent

With a [`bus`][pashe.backends.NearCacheBackend(bus)], each process hears of a write at once and drops its copy. Then
`local_ttl` only bounds how long a lost message matters, and may be minutes.
[Invalidation buses](invalidation/index.md) tell how it works and which bus to choose.

## Resubscribe after a loss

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

### The first wait

[`first`][pashe.options.Backoff(first)] is the wait after one failure, 1 second by default. A shorter one brings the
copies back sooner.

### The longest wait

[`longest`][pashe.options.Backoff(longest)] is where the wait stops growing, 30 seconds by default. A longer one
spares a server that is down from every process at once.

## Count the reads from memory

A near cache answers some reads from memory and sends the rest to the shared backend. Its hooks tell you how many
went each way.

=== "Sync"

    ```python hl_lines="3-6 8 10-16"
    --8<-- "backends/near_cache_hooks_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-6 8 10-16"
    --8<-- "backends/near_cache_hooks_async.py"
    ```

Pass the cache's hooks to [`hooks`][pashe.backends.NearCacheBackend(hooks)], such as the metrics
from `pashe.contrib.opentelemetry`.

!!! tip "Give it the hooks of the cache"

    A near cache with no hooks tells you nothing: neither its reads, nor a bus it lost.

### When every copy goes

A near cache drops every copy each time it subscribes to its bus, and whenever bus messages
may have been lost. Each time, it calls [`on_near_clear`][pashe.hooks.Hook.on_near_clear].

### When the subscription fails

When the subscription to the bus fails, the near cache calls `on_error` with
[`Operation.SUBSCRIBE`][pashe.hooks.Operation], and subscribes again after a wait. Until then, every read goes to
the shared backend.

!!! warning "Only a `BackendError` heals on its own"

    A `BackendError` is a lost connection. Any other error, such as a `NOPERM` of Redis, comes back at every attempt:
    it is for you to fix.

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

- A key read by most requests, such as settings or a catalog: put a `NearCacheBackend` in front of Redis.
- Keys written as often as read, or no tolerance for a copy up to `local_ttl` old: no near cache.
- One process, or copies that may live out `local_ttl`: no `bus`, the default.
- Several processes that must drop their copies at once: a bus, as
  [Choosing a bus](invalidation/index.md#choosing-a-bus) tells.
- Sync code over one Redis node, and no near cache of pashe: the client-side cache of redis-py, on
  [Redis](../redis-backend.md).
