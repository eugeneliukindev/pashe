# InvalidationBus

```python
from pashe.buses import AsyncInvalidationBus, InvalidationBus
```

[`InvalidationBus`][pashe.buses.InvalidationBus] is the base class of a bus of your own.

Needs: a [`NearCacheBackend`](index.md), in several processes.

## Basic usage

Using another transport, such as Kafka? Subclass
it, or `AsyncInvalidationBus`, from
`pashe.buses`, and pass it as `Invalidation(bus)`. It reaches wherever your transport does.

You write two methods. [`publish`][pashe.buses.InvalidationBus.publish] sends the keys that
changed. [`subscribe`][pashe.buses.InvalidationBus.subscribe] is a generator of the keys
others changed: yield `None` once you are subscribed, and raise `BackendError` when the connection is lost. The near cache
then keeps no copies, waits, and subscribes again, so you write no reconnects. The near cache reads it in a
task or a thread of its own, so an error of
your bus, or of its hooks, never mixes with the other's. On the sync side, yield an empty list at
least once a second while nothing changes, so the near cache can stop reading when it closes.
How long it waits is
[`resubscribe`](index.md#resubscribe).

=== "Sync"

    ```python hl_lines="32"
    --8<-- "backends/custom_bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="29"
    --8<-- "backends/custom_bus_async.py"
    ```
