# OtelMetricsHook

```python
from pashe.contrib.opentelemetry import OtelMetricsHook
```

[`OtelMetricsHook`][pashe.contrib.opentelemetry.OtelMetricsHook] records metrics of OpenTelemetry.

Needs: the `opentelemetry` extra.

## Basic usage

=== "Sync"

    ```python hl_lines="8 10-11"
    --8<-- "observability/otel_metrics_sync.py"
    ```

=== "Async"

    ```python hl_lines="8 10-11"
    --8<-- "observability/otel_metrics_async.py"
    ```

The near cache takes the hook too, for its reads.

## Parameters

| Name | What it is |
| --- | --- |
| [`meter`](#meter) | where it creates its instruments |

## `meter`

It creates its instruments in the [`meter`][pashe.contrib.opentelemetry.OtelMetricsHook(meter)] you give, the meter
`pashe` of the global provider by default.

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
| `pashe.near.flushes`, `{flush}` | `pashe_near_flushes_total` | every time such a near cache dropped every copy | |
| `pashe.circuit.changes`, `{change}` | `pashe_circuit_changes_total` | every time a `CircuitBreaker` given the hook opened or closed | state: `open`, `closed` |

### Labels

A call's key is never a label, because each key would create its own series. The same goes for a
rate limit's key, so rate limit calls count by result only.

## SDK

The extra installs only the API, as OpenTelemetry asks libraries to do. Your app sets up the SDK
and its exporters. Without them, the hook records nothing and costs next to nothing.
