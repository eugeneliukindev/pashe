# StatsHook

You want to know whether the cache works: how many calls hit it? In production, metrics answer
that: see [OpenTelemetry](opentelemetry/index.md) and [Prometheus](prometheus.md). In development or in
a test, a [`StatsHook`][pashe.hooks.StatsHook] is enough.

!!! abstract "API Reference"

    [`StatsHook`][pashe.hooks.StatsHook] -
    [`CallStats`][pashe.hooks.CallStats]

=== "Sync"

    ```python hl_lines="29 32"
    --8<-- "observability/stats_sync.py"


    --8<-- "observability/stats_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "observability/stats_async.py"


    --8<-- "observability/stats_async.use"
    ```

## `stats`

[`stats()`][pashe.hooks.StatsHook.stats] returns a copy of the counts by function, each a
[`CallStats`][pashe.hooks.CallStats]: how many calls each status answered, in `statuses`, all of them, in `calls`, and
the share answered without a load, in `hit_ratio`. A stale answer counts as a hit, since the function didn't
run. `clear()` forgets
the counts, as between two tests.

## Scope

The counts live in this process. That's what you want in a test, and why production needs
metrics instead.
