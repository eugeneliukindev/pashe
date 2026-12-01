# RedisPubSubBus

[`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] works over any Redis or Valkey, on one node
or on a Redis Cluster. The near cache that writes publishes the keys it changed, and every other
one drops its copies of them.

Needs: a [`NearCacheBackend`](index.md), in several processes.

## Basic usage

Pass it to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python hl_lines="11"
    --8<-- "backends/bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="11"
    --8<-- "backends/bus_async.py"
    ```

1. A process writes a key, and its near cache publishes the key on the bus.
2. Redis passes the message to every process that listens.
3. Each drops its copy of that key, and its next read takes the value from Redis.

Process 2 changes a price that process 1 has a copy of. The message carries the key alone: it drops the copy and leaves
Redis as it is. The next call takes the new price from there:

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
    time        process 1                     Redis                       process 2
                    |                           |                             |
    0 s          copy: 40                       40                            |
                    |                           |                             |
    1 s             |                           |                  set_price("Kettle", 45)
                    |                           |<----- SET price:Kettle -----|
                 copy: 40                       45                            |
                    |<... bus: price:Kettle ....|<.... bus: price:Kettle .....|
                 no copy                        45                            |
                    |                           |                             |
    2 s             |---- GET price:Kettle ---->|                             |
                    |<----------- 45 -----------|                             |
                 copy: 45                       45                            |
                    |                           |                             |
    5 s             |                           |                             |
                    |                           |                             |
    6 s         answers 45                      |                             |
                    |                           |                             |
                 copy: 45                       45                            |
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
    time        process 1                     Redis                       process 2
                    |                           |                             |
    0 s          copy: 40                       40                            |
                    |                           |                             |
    1 s             |                           |                  set_price("Kettle", 45)
                    |                           |<----- SET price:Kettle -----|
                 copy: 40                       45                            |
                    |                           |                             |
                    |                           |                             |
                    |                           |                             |
    2 s         answers 40                      |                             |
                    |                           |                             |
                    |                           |                             |
                    |                           |                             |
    5 s         ======================== local_ttl=5 ends =========================
                    |                           |                             |
    6 s             |---- GET price:Kettle ---->|                             |
                    |<----------- 45 -----------|                             |
                 copy: 45                       45                            |
    ```

!!! tip "`delete` or a tag, when processes write at once"

    A [`set`](../../cache/cached.md#set) may lose to a load of another process that read the old row: see
    [Races](../../cache/cached.md#races). After a `delete` Redis has nothing, so the next call asks the database.

## Parameters

| Name | What it is |
| --- | --- |
| [`client`][pashe.contrib.redis.RedisPubSubBus(client)] | a client of redis-py |
| [`channel`](#channel) | where the messages go |
| [`delivery`](#delivery) | to which nodes of a cluster |
| [`reconnect`](#reconnect) | how long it waits after a failure |
| [`breaker`](#breaker) | skips a Redis that's down |

## Methods

| Name | What it is |
| --- | --- |
| [`publish`](#publish) | tells the near caches that keys changed |

## `channel`

If every write goes through pashe, the near cache that writes publishes the changed keys on a
[`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]. `AsyncRedisPubSubBus` is the async
side: see [both with and without a bus](index.md#bus).

Give every process of one cache the same channel. Two caches that shouldn't hear each other get
different channels. Writes that skip pashe, from another service or by hand, aren't published, so
those copies live out their `local_ttl`.

Near caches can share a bus and its client. The async Redis Cluster client has pub/sub from
redis-py 8 on. With an older redis-py, `AsyncRedisPubSubBus` refuses it with
`InvalidOptionsError`.

## `delivery`

On a Redis Cluster, a plain `PUBLISH` reaches every node, so each write costs every node of the
cluster a message. Pass
[`delivery=PubSubDelivery.SHARDED`][pashe.contrib.redis.RedisPubSubBus(delivery)] to send with
`SPUBLISH` instead: only the nodes that serve the slot of the channel get it. It works on one
node too, and needs Redis or Valkey 7 or later: an older server refuses `SPUBLISH`, and a write
raises the `ResponseError` of redis-py. When the cluster moves the slot of the channel, the near
caches subscribe again and drop every copy, as after a lost connection. Give every process of one
cache the same `delivery`, as the same channel.

## `reconnect`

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

## `breaker`

Give the bus the [`breaker`][pashe.contrib.redis.RedisPubSubBus(breaker)] of the backend over the same Redis, so both
skip it together: see [CircuitBreaker](../circuit-breaker/index.md).

=== "Sync"

    ```python hl_lines="13"
    --8<-- "backends/bus_breaker_sync.py"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "backends/bus_breaker_async.py"
    ```

## `publish`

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

## Lost messages

A message sent while a process is disconnected never reaches it. So whenever a bus can't be sure
it heard everything, say after a connection error, the near cache drops all its copies and starts
listening again on its own.

## Failed publishes

A publish that fails because Redis is down isn't raised, because the write itself succeeded. The
other processes then drop their copies within `local_ttl` at the latest.

## `NoOpBus`

[`NoOpBus`][pashe.buses.NoOpBus] tells nobody, and it's the default. Copies of other processes live out their
`local_ttl`. Take it for one process, or when an answer a few seconds old is fine.

## Which bus to take

| Bus | Take it when |
| --- | --- |
| [`RedisPubSubBus`](redis-pubsub-bus.md) | several processes keep copies of what Redis has |
| [`NoOpBus`](#noopbus), the default | there's one process, or copies may live out their `local_ttl` |
| [your own](invalidation-bus.md) | your messages go over another transport, such as NATS |
