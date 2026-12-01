# InvalidationBus

```python
from pashe.buses import AsyncInvalidationBus, InvalidationBus
```

[`InvalidationBus`][pashe.buses.InvalidationBus] is the base class of a bus of your own.

Needs: a [`NearCacheBackend`](index.md), in several processes.

## Basic usage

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
