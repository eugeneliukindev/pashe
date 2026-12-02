# RedisBackend

[`RedisBackend`][pashe.contrib.redis.RedisBackend], from the `redis` extra, stores entries in Redis
or a [server that speaks its protocol](index.md#supported-servers): Valkey, Dragonfly, KeyDB or Garnet, on one
node or in a cluster. Every process that uses the same server shares the entries.

!!! note ""

    Needs the `redis` extra.
    Shared by every process of every machine.
    It finds its keys, so `delete_all` works.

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

[`AsyncRedisBackend`][pashe.contrib.redis.AsyncRedisBackend] takes a `redis.asyncio.Redis`. The
backend takes over its client and closes it when it's done.

Which servers it works with: [Supported servers](index.md#supported-servers).

The [`client`][pashe.contrib.redis.RedisBackend(client)] is made by redis-py, with two requirements.
The backend refuses another client when
it's created.

1. `decode_responses` is off, because a backend stores bytes.
2. `socket_timeout` is set, so a Redis that hangs fails the call instead of holding it.

## Parameters

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`client`](#client) | required | never: it's yours, with its timeouts and retries |
| [`breaker`](#breaker) | none | a server that's down must not hold the calls |

### `client`

What you set on the [`client`][pashe.contrib.redis.RedisBackend(client)] decides how long a call waits.

#### Timeouts

redis-py 8 sets a `socket_timeout` of 5 seconds, so the other examples in these docs leave it out.
Before redis-py 8 a client has none: pass it there.

For a cache, 5 seconds is long: every call waits that long for a Redis that hangs before the
fallback or a breaker steps in. `socket_timeout=1` gives up sooner.

#### Retries

redis-py 8 tries a failed command again, up to ten times with growing pauses. When Redis is down, each
call then waits more than 4 seconds, whatever its timeouts are. Turn the retries off for a cache, with
`retry=Retry(NoBackoff(), retries=0)`, as under [`breaker`](#breaker).

#### Cluster

Pass the same backend a cluster client. You give the client one node, and it finds the others.

=== "Sync"

    ```python hl_lines="3 6-7"
    --8<-- "backends/cluster_sync.py"
    ```

=== "Async"

    ```python hl_lines="3 6-7"
    --8<-- "backends/cluster_async.py"
    ```

pashe needs no atomicity across keys, so tags, batches, locks, rate limits and a near cache with
`RedisPubSubBus` work the same as on one node.

##### Commands

1. A command for one key goes to the node that owns the key's slot.
2. A cached call reads its entry and the versions of its tags with one `MGET` per node they live on.
3. A batch writes with one pipeline per node.

#### Client-side caching

In sync code, redis-py can cache reads itself. Give `RedisBackend` a client made with
`protocol=3, cache_config=CacheConfig()`, and reads come from memory, with Redis telling the
client when to drop them.

redis-py has no such cache for async clients: there, a [near cache](near-cache-backend/index.md) does the job.

### `breaker`

When Redis is down, a cached call loads from the source, and the error goes to `on_error`.
[Fallback](../cache/fallback.md) shows how to spare the source meanwhile.

Every call waits for the timeout meanwhile. [`breaker`][pashe.contrib.redis.RedisBackend(breaker)] skips Redis for a
while after it failed several times in a row, so calls don't wait for its timeout:
see [CircuitBreaker](circuit-breaker/index.md).
