# Stats in development

You want to know whether the cache works: how many calls hit it? In production, metrics answer
that: see [OpenTelemetry](opentelemetry.md) and [Prometheus](prometheus.md). In development or in
a test, a [`StatsHook`][pashe.hooks.StatsHook] is enough:

=== "Sync"

    ```python hl_lines="5-6 17"
    --8<-- "observability/stats_sync.py"
    ```

=== "Async"

    ```python hl_lines="5-6 17"
    --8<-- "observability/stats_async.py"
    ```

[`stats()`][pashe.hooks.StatsHook.stats] returns a copy of the counts by function, each a
[`CallStats`][pashe.hooks.CallStats]: how many calls each status answered, and the share answered
without a load. A stale answer counts as a hit, since the function didn't run. `clear()` forgets
the counts, as between two tests.

The counts live in this process. That's what you want in a test, and why production needs
metrics instead.

## Recap

- `StatsHook()` among the hooks, `stats()` to read: a hit ratio with no metrics server.
- Next: [Logging](logging.md).
