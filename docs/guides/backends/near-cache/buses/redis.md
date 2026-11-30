# RedisPubSubBus

[`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] works over any Redis or Valkey, on one node
or on a Redis Cluster. The near cache that writes publishes the keys it changed, and every other
one drops its copies of them.

!!! abstract "API Reference"

    [`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] -
    [`PubSubDelivery`][pashe.contrib.redis.PubSubDelivery] -
    [`Backoff`][pashe.buses.Backoff]

Pass it to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python hl_lines="11"
    --8<-- "backends/bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="11"
    --8<-- "backends/bus_async.py"
    ```

## `channel`

If every write goes through pashe, the near cache that writes publishes the changed keys on a
[`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]. `AsyncRedisPubSubBus` is the async
side: see [both with and without a bus](../bus.md).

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

## Writes past pashe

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
skip it together: see [CircuitBreaker](../../../breakers/circuit-breaker.md).

=== "Sync"

    ```python hl_lines="13"
    --8<-- "backends/bus_breaker_sync.py"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "backends/bus_breaker_async.py"
    ```

## Failed publishes

A publish that fails because Redis is down isn't raised, because the write itself succeeded. The
other processes then drop their copies within `local_ttl` at the latest.
