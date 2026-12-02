# InvalidationBus

[`InvalidationBus`][pashe.buses.InvalidationBus] is the base class of a bus of your own.

| | |
| --- | --- |
| Import | `from pashe.buses import AsyncInvalidationBus, InvalidationBus` |
| Needs | an [`Invalidation`](index.md) of a [`NearCacheBackend`](../index.md), in several processes |

## Basic usage

Using another transport, such as Kafka? Subclass it, or
[`AsyncInvalidationBus`][pashe.buses.AsyncInvalidationBus], and write two methods:

=== "Sync"

    ```python hl_lines="32"
    --8<-- "backends/custom_bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="29"
    --8<-- "backends/custom_bus_async.py"
    ```

## Methods

### `publish`

[`publish`][pashe.buses.InvalidationBus.publish] sends the keys that changed, or `None` for every key. It raises
`BackendError` when it can't: the write itself succeeded, so the near cache tells its hooks, and the next message drops
every copy of the others.

### `subscribe`

[`subscribe`][pashe.buses.InvalidationBus.subscribe] is a generator of the keys others changed:

1. Yield `None` once you are subscribed, as messages before it are lost, and whenever others may be. Every copy goes.
2. Yield the keys of each message.
3. On the sync side, yield an empty list at least once a second while nothing changes, so the near cache can stop.
4. Raise `BackendError` when the connection is lost. The near cache has no copies then, and subscribes again, as
   [`resubscribe`](index.md#resubscribe) says, so you write no reconnects.

The near cache reads it in a task or a thread of its own, so an error of your bus never mixes with one of your calls.
