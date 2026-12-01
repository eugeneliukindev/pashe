# Near cache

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

- [`local`][pashe.backends.NearCacheBackend(local)]: the copies of this process: a `MemoryBackend`. See
  [Copies](#copies).
- [`shared`][pashe.backends.NearCacheBackend(shared)]: the entries of every process: any other backend.
- [`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)]: how long a copy answers. See [Freshness](#freshness).
- [`bus`][pashe.backends.NearCacheBackend(bus)]: tells other processes what changed. See [Telling other
  processes](#telling-other-processes).
- [`hooks`][pashe.backends.NearCacheBackend(hooks)]: hear of reads and flushes. See [Near
  cache](hooks.md#of-a-near-cache).

## Copies

1. A read looks in local memory first. If there's a copy, you get it right away.
2. If there's no copy, the read goes to the shared backend, and the value is copied to local memory
   for `local_ttl` seconds. The limits of `local` cap the number of copies:
   `MemoryBackend(max_entries=...)`, `1000` by default.
3. A write goes to the shared backend and drops this process's copy of the key, so the next read
   here gets the new value.
4. Other processes still have their copies. Without a bus, each keeps returning its copy for up to
   `local_ttl`: that's how stale a near cache can get. With a bus, they hear about the write right
   away.

## Freshness

When another process writes a key and no bus tells you, your copy can still be returned for
[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

## Telling other processes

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

    ```text title="Timeline"
    who        process 1     process 2     bus           process 1
    call       get_price     set_price                   get_price
    copy of 1  40                          drops 40      empty
    Redis                    drops 40                    empty
    SQL                      UPDATE                      SELECT
    result     HIT 40                                    MISS 45
    -----------+-------------+-------------+-------------+-------------> time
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

    ```text title="Timeline"
    who        process 1     process 2     process 1     process 1
    call       get_price     set_price     get_price     get_price
    copy of 1  40                          40            ended
    Redis                    drops 40                    empty
    SQL                      UPDATE                      SELECT
    result     HIT 40                      HIT 40, old   MISS 45
    -----------+-------------+-------------+-------------+-------------> time
    ```

[Buses](#buses) tells which there are, and how each works.

## Whether to take one

| You have | Take | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | [`local` and `shared`](#copies) |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [`bus`](#telling-other-processes) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [`delivery`](#on-a-cluster) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [Writes past pashe](#writes-past-pashe) |
| one process, or copies that may live out `local_ttl` | `NoOpBus`, the default | [`local_ttl`](#freshness) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [RedisBackend](redis.md) |

## Buses

A bus tells the [near cache](#telling-other-processes) of every process which keys changed.

### Which bus to take

| Bus | Take it when |
| --- | --- |
| [`RedisPubSubBus`](#redis-pubsub) | several processes keep copies of what Redis has |
| [`NoOpBus`](#noopbus), the default | there's one process, or copies may live out their `local_ttl` |
| [your own](#custom-bus) | your messages go over another transport, such as NATS |

### `NoOpBus`

[`NoOpBus`][pashe.buses.NoOpBus] tells nobody, and it's the default. Copies of other processes live out their
`local_ttl`. Take it for one process, or when an answer a few seconds old is fine.

## Redis Pub/Sub

[`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] works over any Redis or Valkey, on one node
or on a Redis Cluster. The near cache that writes publishes the keys it changed, and every other
one drops its copies of them.

Pass it to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python hl_lines="11"
    --8<-- "backends/bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="11"
    --8<-- "backends/bus_async.py"
    ```

### Parameters

- [`client`][pashe.contrib.redis.RedisPubSubBus(client)]: a client of redis-py.
- [`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]: where the messages go. See [Channel](#channel).
- [`delivery`][pashe.contrib.redis.RedisPubSubBus(delivery)]: to which nodes of a cluster. See [On a
  cluster](#on-a-cluster).
- [`reconnect`][pashe.contrib.redis.RedisPubSubBus(reconnect)]: how long it waits after a failure. See
  [Reconnecting](#reconnecting).
- [`breaker`][pashe.contrib.redis.RedisPubSubBus(breaker)]: skips a Redis that's down. See [With a
  breaker](#with-a-breaker).

### Methods

- [`publish()`][pashe.contrib.redis.RedisPubSubBus.publish]: tells the near caches that keys changed. See [Writes past
  pashe](#writes-past-pashe).
- [`subscribe()`][pashe.buses.InvalidationBus.subscribe]: the keys others changed: the near cache calls it.

### Channel

If every write goes through pashe, the near cache that writes publishes the changed keys on a
[`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]. `AsyncRedisPubSubBus` is the async
side: see [both with and without a bus](#telling-other-processes).

Give every process of one cache the same channel. Two caches that shouldn't hear each other get
different channels. Writes that skip pashe, from another service or by hand, aren't published, so
those copies live out their `local_ttl`.

Near caches can share a bus and its client. The async Redis Cluster client has pub/sub from
redis-py 8 on. With an older redis-py, `AsyncRedisPubSubBus` refuses it with
`InvalidOptionsError`.

### Writes past pashe

A write that skips every near cache isn't published: a worker that caches without one, a script,
a `DEL` or `FLUSHDB` by hand. The copies of those keys live out their `local_ttl`. To drop them at
once, publish on the bus yourself, from any process: name the keys as Redis keeps them, with the
prefix of the cache, or publish `None` to drop every copy. `AsyncRedisPubSubBus` is the async side.

=== "Sync"

    ```python
    --8<-- "backends/publish_by_hand_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/publish_by_hand_async.py"
    ```

Give that bus the channel and the `delivery` of the near caches.

### Lost messages

A message sent while a process is disconnected never reaches it. So whenever a bus can't be sure
it heard everything, say after a connection error, the near cache drops all its copies and starts
listening again on its own.

### Reconnecting

How long it waits before it listens again is
[`reconnect`][pashe.contrib.redis.RedisPubSubBus(reconnect)], a
[`Backoff`][pashe.buses.Backoff] from `pashe.buses`: longer after each failure in a row.
While it waits, the near cache hears nothing, so it
reads Redis past its copies. A shorter wait gets it back sooner; a longer one spares a Redis that is
down from every process at once.

```python
from redis import Redis

from pashe.buses import Backoff
from pashe.contrib.redis import RedisPubSubBus

client = Redis.from_url("redis://localhost:6379/0")
bus = RedisPubSubBus(client, reconnect=Backoff(first=0.5, longest=10))
```

### Failed publishes

A publish that fails because Redis is down isn't raised, because the write itself succeeded. The
other processes then drop their copies within `local_ttl` at the latest.

### On a cluster

On a Redis Cluster, a plain `PUBLISH` reaches every node, so each write costs every node of the
cluster a message. Pass
[`delivery=PubSubDelivery.SHARDED`][pashe.contrib.redis.RedisPubSubBus(delivery)] to send with
`SPUBLISH` instead: only the nodes that serve the slot of the channel get it. It works on one
node too, and needs Redis or Valkey 7 or later: an older server refuses `SPUBLISH`, and a write
raises the `ResponseError` of redis-py. When the cluster moves the slot of the channel, the near
caches subscribe again and drop every copy, as after a lost connection. Give every process of one
cache the same `delivery`, as the same channel.

### With a breaker

Give the bus the [`breaker`][pashe.contrib.redis.RedisPubSubBus(breaker)] of the backend over the same Redis, so both
skip it together: see [CircuitBreaker](breakers.md#circuit-breaker).

=== "Sync"

    ```python hl_lines="13"
    --8<-- "backends/bus_breaker_sync.py"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "backends/bus_breaker_async.py"
    ```

## Custom bus

[`InvalidationBus`][pashe.buses.InvalidationBus] is the base class of a bus of your own.
Using another transport, such as NATS or Kafka? Subclass
it, or `AsyncInvalidationBus`, from
`pashe.buses`, and pass it as `bus=`. It reaches wherever your transport does.

You write two methods. [`publish`][pashe.buses.InvalidationBus.publish] sends the keys that
changed. [`subscribe`][pashe.buses.InvalidationBus.subscribe] is a generator of the keys
others changed: yield `None` whenever messages may have been lost, such as after a reconnect, and
reconnect on your own. The near cache reads it in a task or a thread of its own, so an error of
your bus, or of its hooks, never mixes with the other's. On the sync side, yield an empty list at
least once a second while nothing changes, so the near cache can stop reading when it closes.
A generator that keeps failing is opened again ever less often, up to 30 seconds apart.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "backends/custom_bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="28"
    --8<-- "backends/custom_bus_async.py"
    ```
