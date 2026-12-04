# Redis

[`RedisBackend`][pashe.contrib.redis.RedisBackend], from the `redis` extra, stores entries in Redis
or a [server that speaks its protocol](index.md#supported-servers): Valkey, Dragonfly, KeyDB or Garnet, on one
node or in a cluster. Every process that uses the same server shares the entries.

!!! note ""

    Needs the [`redis` extra](../../installation.md#backends-and-buses), or the [`glide`
    extra](../../installation.md#backends-and-buses) for Valkey GLIDE.

## Basic usage

Make a client of redis-py, and give it to the backend:

=== "Sync"

    ```python hl_lines="3 5"
    --8<-- "backends/redis_sync.py"
    ```

=== "Async"

    ```python hl_lines="3 5"
    --8<-- "backends/redis_async.py"
    ```

=== "Sync, GLIDE"

    ```python hl_lines="3 5"
    --8<-- "backends/glide_sync.py"
    ```

=== "Async, GLIDE"

    ```python hl_lines="3 5"
    --8<-- "backends/glide_async.py"
    ```

## Give it a client

The [`client`][pashe.contrib.redis.RedisBackend(client)] is made by redis-py, with two requirements. The backend
refuses another client when it's created.

1. `decode_responses` is off, because a backend stores bytes.
2. `socket_timeout` is set, so a Redis that hangs fails the call instead of holding it.

[`AsyncRedisBackend`][pashe.contrib.redis.AsyncRedisBackend] takes a `redis.asyncio.Redis`. What you set on the client
decides how long a call waits.

!!! note

    The backend takes over its client and closes it when it's done: don't close it yourself.

## Use Valkey GLIDE

[`GlideBackend`][pashe.contrib.glide.GlideBackend] and [`AsyncGlideBackend`][pashe.contrib.glide.AsyncGlideBackend]
of [Valkey GLIDE](https://glide.valkey.io/) take the
[`configuration`][pashe.contrib.glide.GlideBackend(configuration)] of a client in place of a client: a
`GlideClientConfiguration` of one node, or a `GlideClusterClientConfiguration` of a cluster. The backend creates the
client when the cache opens, as in `async with AsyncCache(...)`, or else on its first command, so it's made without
a server, and closes it when it's done.

GLIDE ends a command after `request_timeout`, 250 ms by default, and connects again on its own. On a cluster it splits
the commands of many keys by node itself, as redis-py does for pashe.

!!! note

    GLIDE has no build for Python 3.15 nor for a Python without the GIL yet: there the `glide` extra installs nothing.

## Skip a dead server

When Redis is down, every call waits for its timeout. [`breaker`][pashe.contrib.redis.RedisBackend(breaker)] skips
Redis after it failed several times in a row: see [CircuitBreaker](../breakers/circuit-breaker.md).

## Timeouts

redis-py 8 sets a `socket_timeout` of 5 seconds, so the other examples in these docs leave it out.
Before redis-py 8 a client has none: pass it there.

!!! tip "Use `socket_timeout=1` for a cache"

    With 5 seconds, every call waits that long for a Redis that hangs, before the fallback or a breaker steps in.

## Retries

!!! warning "redis-py 8 retries a failed command ten times"

    It retries with growing pauses, so when Redis is down each call waits more than 4 seconds, whatever its timeouts
    are. Turn the retries off for a cache, with `retry=Retry(NoBackoff(), retries=0)`.

## Cluster

Pass the same backend a cluster client. You give the client one node, and it finds the others.

=== "Sync"

    ```python hl_lines="3 6-7"
    --8<-- "backends/cluster_sync.py"
    ```

=== "Async"

    ```python hl_lines="3 6-7"
    --8<-- "backends/cluster_async.py"
    ```

Tags, batches, locks, rate limits and a near cache with `RedisPubSubBus` work the same as on one node.

??? info "How commands reach the nodes"

    pashe needs no atomicity across keys:

    1. A command for one key goes to the node that owns the key's slot.
    2. A cached call reads its entry and the versions of its tags with one `MGET` per node they live on.
    3. A batch writes with one pipeline per node.

## Client-side caching

In sync code, redis-py can cache reads itself. Give `RedisBackend` a client made with
`protocol=3, cache_config=CacheConfig()`, and reads come from memory, with Redis telling the
client when to drop them.

!!! note

    redis-py has no such cache for async clients: there, a [near cache](near-cache-backend/index.md) does the job.

## Choosing a library

- Redis or a server that speaks its protocol: `RedisBackend` or `AsyncRedisBackend` of `pashe.contrib.redis`.
- Valkey GLIDE in your service already, such as on Amazon ElastiCache: `GlideBackend` or `AsyncGlideBackend` of
  `pashe.contrib.glide`.
