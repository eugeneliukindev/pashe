# Redis pub/sub

[`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] works over Redis, Valkey, Dragonfly, KeyDB
or Garnet, on one node or in a cluster: see the [supported servers](../../index.md#supported-servers).
The near cache that writes publishes the keys it changed, and every other one drops its copies of them.

## Basic usage

Pass it to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python hl_lines="5 11"
    --8<-- "backends/bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="5 11"
    --8<-- "backends/bus_async.py"
    ```

## Give it a client and a channel

[`client`][pashe.contrib.redis.RedisPubSubBus(client)] is a client of redis-py.

If every write goes through pashe, the near cache that writes publishes the changed keys on a
[`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]. `AsyncRedisPubSubBus` is the async
side.

Give every process of one cache the same channel. Two caches that shouldn't hear each other get
different channels. Writes that skip pashe, from another service or by hand, aren't published, so
those copies live out their `local_ttl`.

Near caches can share a bus and its client. The async Redis Cluster client has pub/sub from
redis-py 8 on. With an older redis-py, `AsyncRedisPubSubBus` refuses it with
`InvalidOptionsError`.

## Spare the nodes of a cluster

On a Redis Cluster, a plain `PUBLISH` reaches every node, so each write costs every node of the
cluster a message. Pass
[`delivery=PubSubDelivery.SHARDED`][pashe.contrib.redis.RedisPubSubBus(delivery)] to send with
`SPUBLISH` instead: only the nodes that serve the slot of the channel get it. It works on one
node too, and needs Redis or Valkey 7 or later: an older server refuses `SPUBLISH`, and a write
raises the `ResponseError` of redis-py. When the cluster moves the slot of the channel, the near
caches subscribe again and drop every copy, as after a lost connection. Give every process of one
cache the same `delivery`, as the same channel.

## Skip a dead server

Give the bus the [`breaker`][pashe.contrib.redis.RedisPubSubBus(breaker)] of the backend over the same Redis, so both
skip it together: see [CircuitBreaker](../../../breakers/circuit-breaker.md).

=== "Sync"

    ```python hl_lines="6 9 12-13"
    --8<-- "backends/bus_breaker_sync.py"
    ```

=== "Async"

    ```python hl_lines="6 9 12-13"
    --8<-- "backends/bus_breaker_async.py"
    ```

## Publish writes that skip pashe

A write that skips every near cache isn't published: a worker that caches without one, a script,
a `DEL` or `FLUSHDB` by hand. The copies of those keys live out their `local_ttl`. To drop them at
once, publish on the bus yourself, from any process: name the keys as Redis stores them, with the
prefix of the cache, or publish `None` to drop every copy. `AsyncRedisPubSubBus` is the async side.

=== "Sync"

    ```python hl_lines="3 5 10 15"
    --8<-- "backends/publish_by_hand_sync.py"
    ```

=== "Async"

    ```python hl_lines="3 5 10 15"
    --8<-- "backends/publish_by_hand_async.py"
    ```

Give that bus the channel and the `delivery` of the near caches.
