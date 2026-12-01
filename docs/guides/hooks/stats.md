# StatsHook

[`StatsHook`][pashe.hooks.StatsHook] counts how calls were answered, in the process.
You want to know whether the cache works: how many calls hit it? In production, metrics answer
that: see [OpenTelemetry](opentelemetry.md) and [Prometheus](prometheus.md). In development or in
a test, this hook is enough.

## Basic usage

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

## Methods

- [`stats()`][pashe.hooks.StatsHook.stats]: a copy of the counts. See [Counts](#counts).
- [`clear()`][pashe.hooks.StatsHook.clear]: forgets them, as between two tests.

## Counts

[`stats()`][pashe.hooks.StatsHook.stats] returns a copy of the counts by function, each a
[`CallStats`][pashe.hooks.CallStats]: how many calls each status answered, in `statuses`, all of them, in `calls`, and
the share answered without a load, in `hit_ratio`. A stale answer counts as a hit, since the function didn't
run. `clear()` forgets
the counts, as between two tests.

## Scope

The counts live in this process. That's what you want in a test, and why production needs
metrics instead.
