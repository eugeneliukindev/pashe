# StatsHook

```python
from pashe.hooks import StatsHook
```

[`StatsHook`][pashe.hooks.StatsHook] counts how calls were answered, in the process.

## Basic usage

You want to know whether the cache works: how many calls hit it? In production, metrics answer that: see
[OpenTelemetryMetricsHook](opentelemetry-metrics.md) and [PrometheusMetricsHook](prometheus.md). In development or in a
test, this hook is enough.

=== "Sync"

    ```python hl_lines="6 28-29 32 40"
    --8<-- "observability/stats_sync.py"

    --8<-- "observability/stats_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 31 35"
    --8<-- "observability/stats_async.py"

    --8<-- "observability/stats_async.use"
    ```

## Methods

### `stats`

[`stats()`][pashe.hooks.StatsHook.stats] returns a copy of the counts by function.

#### `CallStats`

A [`CallStats`][pashe.hooks.CallStats] tells how many calls of a function each status answered, in `statuses`, all of
them, in `calls`, and the share answered without a load, in `hit_ratio`. A stale answer counts as a hit, since the
function didn't run.

### `clear`

[`clear`][pashe.hooks.StatsHook.clear] forgets the counts, as between two tests.

## Scope

The counts live in this process. That's what you want in a test, and why production needs
metrics instead.
