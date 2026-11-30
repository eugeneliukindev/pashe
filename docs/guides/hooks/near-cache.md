# Near cache

A near cache answers some reads from memory and sends the rest to the shared backend. Its hooks
tell you how many went each way.

!!! abstract "API Reference"

    [`hooks`][pashe.backends.NearCacheBackend(hooks)] -
    [`NearRead`][pashe.hooks.NearRead]

=== "Sync"

    ```python hl_lines="14 16"
    --8<-- "backends/near_cache_hooks_sync.py"
    ```

=== "Async"

    ```python hl_lines="14 16"
    --8<-- "backends/near_cache_hooks_async.py"
    ```

Pass the cache's hooks to [`hooks`][pashe.backends.NearCacheBackend(hooks)], such as the metrics
from `pashe.contrib.opentelemetry`. A near cache with no hooks tells you nothing.

## `on_near_flush`

A near cache drops every copy when it starts listening to its bus, and again whenever bus messages
may have been lost. Each time, it calls [`on_near_flush`][pashe.hooks.Hook.on_near_flush].

## `Operation.LISTEN`

If an error other than a lost connection happens while the near cache follows its bus, such as a
`NOPERM` of Redis or a bug of your own bus, the near cache calls `on_error` with
[`Operation.LISTEN`][pashe.hooks.Operation], drops every copy, as one may be stale, and calls `on_near_flush`. A lost
connection is the bus's own: it reconnects and drops every copy. A hook that raises while the
near cache drops its copies is a bug of the hook: following the bus stops, and closing the near
cache raises the error.
