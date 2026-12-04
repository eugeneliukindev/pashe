# Prometheus

[`PrometheusMetricsHook`][pashe.contrib.prometheus.PrometheusMetricsHook] records the same metrics as
[`OpenTelemetryMetricsHook`](opentelemetry-metrics.md#metrics) through `prometheus_client`, with the names from the
Prometheus column.

!!! note ""

    Needs the [`prometheus` extra](../../installation.md#metrics-and-errors).

## Basic usage

=== "Sync"

    ```python hl_lines="1-3 5-7"
    --8<-- "observability/prometheus_sync.py"
    ```

=== "Async"

    ```python hl_lines="1-3 5-7"
    --8<-- "observability/prometheus_async.py"
    ```

## Use one hook per registry

Make one hook per registry and give it to every cache and every near cache.

!!! warning "A second hook on the same registry raises"

    `prometheus_client` raises a `ValueError`, because the hook's metrics are there already.

To use a separate registry, as tests do, pass it to
[`registry`][pashe.contrib.prometheus.PrometheusMetricsHook(registry)]. The load histogram uses
the default `prometheus_client` buckets.
