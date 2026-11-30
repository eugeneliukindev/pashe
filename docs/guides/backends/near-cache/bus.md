# bus

A [`bus`][pashe.backends.NearCacheBackend(bus)] carries "these keys changed" between the near
caches in every process. Only key names travel, never values. A near cache starts listening to its
bus on its first read. When a process hears about a key, it drops its copy, so its next read goes
to the shared backend.

!!! abstract "API Reference"

    [`bus`][pashe.backends.NearCacheBackend(bus)]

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

    ```text title="Who is asked"
    process 1   HIT    you ---> copy                             40
    process 2          set_price("Kettle", 45)                   gone from Redis
                       bus ...> copy                             gone from process 1
    process 1   MISS   you ---> copy ---> Redis ---> database    45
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

    ```text title="Who is asked"
    process 1   HIT    you ---> copy                             40
    process 2          set_price("Kettle", 45)                   gone from Redis
    process 1   HIT    you ---> copy                             40, the old one
    process 1   MISS   you ---> copy ---> Redis ---> database    45, the copy ended
    ```

[Buses](buses/index.md) tells which there are, and how each works.
