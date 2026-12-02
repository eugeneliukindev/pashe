# Invalidation

[`Invalidation`][pashe.buses.Invalidation] is how the near caches of every process tell each other which keys changed.

| | |
| --- | --- |
| Import | `from pashe.buses import Invalidation` |
| Needs | a [`NearCacheBackend`](../index.md), in several processes |

## Basic usage

Give it a bus, and pass it to the near cache as its [`invalidation`][pashe.backends.NearCacheBackend(invalidation)]:

=== "Sync"

    ```python
    invalidation=Invalidation(RedisPubSubBus(client))
    ```

=== "Async"

    ```python
    invalidation=Invalidation(AsyncRedisPubSubBus(client))
    ```

1. A process writes a key, and its near cache publishes the key on the bus.
2. The bus passes the message to every subscribed process.
3. Each drops its copy of that key, and its next read takes the value from the shared backend.

Process 2 changes a price that process 1 has a copy of. The message carries the key alone: it drops the copy and leaves
Redis as it is. The next call takes the new price from there:

=== "With Invalidation"

    Your copy goes at once.

    === "Sync"

        ```python hl_lines="39 44 52"
        --8<-- "backends/pubsub_bus_sync.py"

        --8<-- "backends/pubsub_bus_sync.use"
        ```

    === "Async"

        ```python hl_lines="41 46 54"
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

=== "Without"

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

    A [`set`](../../../cache/cached.md#set) may lose to a load of another process that read the old row: see
    [Races](../../../cache/cached.md#races). After a `delete` Redis has nothing, so the next call asks the database.

## Parameters

### `bus`

[`bus`][pashe.buses.Invalidation(bus)] carries the keys that changed. Only key names travel, never values. A near
cache subscribes to it with its first read. Which one: see [Which bus to take](#choosing-a-bus).

### `resubscribe`

A near cache that lost its bus reads the shared backend, and subscribes again after a wait:
[`resubscribe`][pashe.buses.Invalidation(resubscribe)], a [`Backoff`](#backoff).

#### `Backoff`

[`Backoff`][pashe.options.Backoff] is a wait twice as long after each failure in a row:

```python
from redis import Redis

from pashe.contrib.redis import RedisPubSubBus
from pashe.buses import Invalidation
from pashe.options import Backoff

client = Redis.from_url("redis://localhost:6379")
invalidation = Invalidation(RedisPubSubBus(client), resubscribe=Backoff(first=0.5, longest=10))
```

##### `first`

[`first`][pashe.options.Backoff(first)] is the wait after one failure, 1 second by default. A shorter one brings the
copies back sooner.

##### `longest`

[`longest`][pashe.options.Backoff(longest)] is where the wait stops growing, 30 seconds by default. A longer one
spares a server that is down from every process at once.

## When there are copies

Only while the process is subscribed, and each subscription begins with none: a message sent while nobody listened is
lost, so no copy of before may answer. Without a subscription every read goes to the shared backend. So it is:

1. Before the bus has answered. [`open`](../../../cache/index.md#open) of the cache subscribes and waits for it, else
   the first read of a process subscribes.
2. While the bus is lost, until it answers again, as [`resubscribe`](#resubscribe) says. The hooks hear of it.
3. In a process just forked, such as a worker of `gunicorn --preload`.
4. In a new event loop, such as a second `asyncio.run`. While two loops run in two threads, the one that subscribed
   has the copies.

## Failed publishes

A publish that fails because Redis is down isn't raised, because the write itself succeeded. The
other processes then drop their copies within `local_ttl` at the latest.

## Choosing a bus

| Bus | Take it when |
| --- | --- |
| [`RedisPubSubBus`](redis-pubsub-bus.md) | several processes store copies of what Redis has |
| none, the default | there's one process, or copies may live out their `local_ttl` |
| [`PsycopgBus`](postgres-bus.md) | you have Postgres and no Redis, and writes are few |
| [`AsyncNATSBus`](nats-bus.md) | you have NATS, and async code |
| [your own](invalidation-bus.md) | your messages go over another transport, such as Kafka |
