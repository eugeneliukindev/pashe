# OpenTelemetry metrics

[`OpenTelemetryMetricsHook`][pashe.contrib.opentelemetry.OpenTelemetryMetricsHook] records metrics of OpenTelemetry.

!!! note ""

    Needs the [`opentelemetry` extra](../../installation.md#metrics-and-errors).

## Basic usage

=== "Sync"

    ```python hl_lines="3-6 8-11"
    --8<-- "observability/opentelemetry_metrics_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-6 8-11"
    --8<-- "observability/opentelemetry_metrics_async.py"
    ```

The near cache takes the hook too, for its reads.

## Use a meter of your own

It creates its instruments in the [`meter`][pashe.contrib.opentelemetry.OpenTelemetryMetricsHook(meter)] you give, the
meter `pashe` of the global provider by default.

## Metrics

OpenTelemetry has no semantic convention for caches yet, so the names follow its general rules
under the `pashe` namespace. OpenTelemetry's Prometheus exporter turns them into the names in the
Prometheus column. [`PrometheusMetricsHook`](prometheus.md) writes the same names, so one
dashboard works with either.

| OpenTelemetry | Prometheus | What it counts | By |
| --- | --- | --- | --- |
| `pashe.calls`, `{call}` | `pashe_calls_total` | every cached call and item of a batch | function, status |
| `pashe.load.duration`, `s` | `pashe_load_duration_seconds` | every run of a function for a call | function |
| `pashe.errors`, `{error}` | `pashe_errors_total` | every error a cache works around | operation, `error.type` |
| `pashe.rate_limit.calls`, `{call}` | `pashe_rate_limit_calls_total` | every call a rate limit counted | result: `allowed`, `refused` |
| `pashe.near.reads`, `{read}` | `pashe_near_reads_total` | every key a near cache read, given the hook | source: `local`, `shared` |
| `pashe.near.clears`, `{clear}` | `pashe_near_clears_total` | every time such a near cache dropped every copy | |
| `pashe.circuit.changes`, `{change}` | `pashe_circuit_changes_total` | every time a `CircuitBreaker` given the hook opened or closed | state: `open`, `closed` |

A call's key and a rate limit's key are never labels, so rate limit calls count by result only:
[keep the key out of labels](index.md#labels).

## SDK

The extra installs only the API, as OpenTelemetry asks libraries to do.

!!! warning "Your app sets up the SDK"

    The SDK and its exporters are yours to install and set up. Without them, the hook records nothing and costs next to
    nothing.
