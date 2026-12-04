# Invalidation buses

Process 2 changes a price, and process 1 keeps its old copy for up to `local_ttl`. With a bus, the near caches of every
process tell each other which keys changed.

## Basic usage

Pass a bus to the near cache as its [`bus`][pashe.backends.NearCacheBackend(bus)]:

=== "Sync"

    ```python
    bus=RedisPubSubBus(client)
    ```

=== "Async"

    ```python
    bus=AsyncRedisPubSubBus(client)
    ```

## How it works

1. A process writes a key, and its near cache publishes the key on the bus.
2. The bus passes the message to every subscribed process.
3. Each drops its copy of that key, and its next read takes the value from the shared backend.

Process 2 changes a price that process 1 has a copy of. The message carries the key alone: it drops the copy and leaves
Redis as it is. The next call takes the new price from there:

=== "With Invalidation"

    Your copy goes at once.

    === "Sync"

        ```python hl_lines="6-8 35-40 43 51"
        --8<-- "backends/pubsub_bus_sync.py"

        --8<-- "backends/pubsub_bus_sync.use"
        ```

    === "Async"

        ```python hl_lines="7-9 37-42 45 53"
        --8<-- "backends/pubsub_bus_async.py"

        --8<-- "backends/pubsub_bus_async.use"
        ```

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant p1 as process 1
        participant redis@{ "type": "database", "alias": "Redis" }
        participant p2 as process 2
        Note over p1: copy: 40
        Note over redis: 40
        Note over p2: 1 s, set_price("Kettle", 45)
        p2->>redis: SET price:Kettle
        Note over p1: copy: 40
        Note over redis: 45
        p2--)redis: bus: price:Kettle
        redis--)p1: bus: price:Kettle
        Note over p1: no copy
        p1->>redis: 2 s, GET price:Kettle
        redis-->>p1: 45
        Note over p1: copy: 45
        Note over p1: 6 s, answers 45
        Note over p1: copy: 45
        Note over redis: 45
    ```

=== "Without"

    You see the old price until the copy ends.

    === "Sync"

        ```python hl_lines="6-8 34-39 42 50"
        --8<-- "backends/near_cache_local_ttl_sync.py"

        --8<-- "backends/near_cache_local_ttl_sync.use"
        ```

    === "Async"

        ```python hl_lines="7-9 36-41 44 52"
        --8<-- "backends/near_cache_local_ttl_async.py"

        --8<-- "backends/near_cache_local_ttl_async.use"
        ```

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant p1 as process 1
        participant redis@{ "type": "database", "alias": "Redis" }
        participant p2 as process 2
        Note over p1: copy: 40
        Note over redis: 40
        Note over p2: 1 s, set_price("Kettle", 45)
        p2->>redis: SET price:Kettle
        Note over p1: copy: 40
        Note over redis: 45
        Note over p1: 2 s, answers 40
        Note over p1,p2: 5 s, local_ttl=5 ends
        p1->>redis: 6 s, GET price:Kettle
        redis-->>p1: 45
        Note over p1: copy: 45
        Note over redis: 45
    ```

!!! tip "`delete` or a tag, when processes write at once"

    A [`set`](../../../cache/cached.md#store-a-result-you-know) may lose to a load of another process that read the old row: see
    [Races](../../../cache/cached.md#races). After a `delete` Redis has nothing, so the next call asks the database.

## When there are copies

Only while the process is subscribed, and each subscription begins with none: a message sent while nobody listened is
lost, so no copy of before may answer. Without a subscription every read goes to the shared backend. So it is:

1. Before the bus has answered. [`open`](../../../cache/index.md#open-it-where-the-application-starts) of the cache subscribes and waits for it, else
   the first read of a process subscribes.
2. While the bus is lost, until it answers again, as
   [`resubscribe`](../index.md#resubscribe-after-a-loss) says. The hooks hear of it.
3. In a process just forked, such as a worker of `gunicorn --preload`.
4. In a new event loop, such as a second `asyncio.run`. While two loops run in two threads, the one that subscribed
   has the copies.

## Failed publishes

!!! note "A failed publish isn't raised"

    The write itself succeeded. The near cache tells its hooks, and the other processes drop their copies within
    `local_ttl` at the latest.

## Choosing a bus

- One process, or copies that may live out their `local_ttl`: no bus, the default.
- Several processes that store copies of what Redis has: [`RedisPubSubBus`](redis-pubsub-bus.md). On a Redis Cluster,
  [spare its nodes](redis-pubsub-bus.md#spare-the-nodes-of-a-cluster).
- Postgres and no Redis, and few writes: [`PsycopgBus`](postgres-bus.md).
- NATS, and async code, such as a near cache over memcached: [`AsyncNATSBus`](nats-bus.md).
- Messages over another transport, such as Kafka: [your own](invalidation-bus.md).
