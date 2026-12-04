# Redis pub/sub

[`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] is an [invalidation bus](index.md) over the pub/sub of Redis,
Valkey, Dragonfly, KeyDB or Garnet, on one node or in a cluster: see the
[supported servers](../../index.md#supported-servers).

## Basic usage

Pass it to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python hl_lines="3-5 8-13"
    --8<-- "backends/bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-5 8-13"
    --8<-- "backends/bus_async.py"
    ```

## Give it a client and a channel

[`client`][pashe.contrib.redis.RedisPubSubBus(client)] is a client of redis-py.

The near caches publish on a [`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]. Give every process of one
cache the same channel. Two caches that shouldn't hear each other get different channels. Near caches can share a bus
and its client.

!!! note "The async Redis Cluster client needs redis-py 8"

    It has pub/sub from redis-py 8 on. With an older redis-py, `AsyncRedisPubSubBus` refuses it with
    `InvalidOptionsError`.

## Spare the nodes of a cluster

On a Redis Cluster, a plain `PUBLISH` reaches every node, so each write costs every node of the
cluster a message. Pass
[`delivery=PubSubDelivery.SHARDED`][pashe.contrib.redis.RedisPubSubBus(delivery)] to send with
`SPUBLISH` instead: only the nodes that serve the slot of the channel get it. It works on one
node too. When the cluster moves the slot of the channel, the near caches subscribe again and drop every copy, as after
a lost connection. Give every process of one cache the same `delivery`, as the same channel.

!!! warning "Needs Redis or Valkey 7 or later"

    An older server refuses `SPUBLISH`, and a write raises the `ResponseError` of redis-py.

## Skip a dead server

Give the bus the [`breaker`][pashe.contrib.redis.RedisPubSubBus(breaker)] of the backend over the same Redis, so both
skip it together: see [CircuitBreaker](../../../breakers/circuit-breaker.md).

=== "Sync"

    ```python hl_lines="3-6 9-15"
    --8<-- "backends/bus_breaker_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-6 9-15"
    --8<-- "backends/bus_breaker_async.py"
    ```

## Publish writes that skip pashe

A write that skips every near cache isn't published: a worker that caches without one, a script,
a `DEL` or `FLUSHDB` by hand. The copies of those keys live out their `local_ttl`. To drop them at
once, publish on the bus yourself, from any process: name the keys as Redis stores them, with the
prefix of the cache, or publish `None` to drop every copy.

=== "Sync"

    ```python hl_lines="3 5 10 15"
    --8<-- "backends/publish_by_hand_sync.py"
    ```

=== "Async"

    ```python hl_lines="3 5 10 15"
    --8<-- "backends/publish_by_hand_async.py"
    ```

!!! warning "The same channel and `delivery` as the near caches"

    Else the near caches never hear what you publish.
