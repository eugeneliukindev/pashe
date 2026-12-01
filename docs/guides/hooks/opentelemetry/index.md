# OpenTelemetry

- API: [`OtelMetricsHook`][pashe.contrib.opentelemetry.OtelMetricsHook] -
  [`OtelSpanEventsHook`][pashe.contrib.opentelemetry.OtelSpanEventsHook]
  { .pashe-api }

[`pashe.contrib.opentelemetry`][pashe.contrib.opentelemetry], from the `opentelemetry` extra, has
two hooks. `OtelMetricsHook` records metrics.
`OtelSpanEventsHook` adds every cached call to
the current span.

=== "Sync"

    ```python hl_lines="10-11"
    --8<-- "observability/opentelemetry_sync.py"
    ```

=== "Async"

    ```python hl_lines="10-11"
    --8<-- "observability/opentelemetry_async.py"
    ```

## SDK

The extra installs only the API, as OpenTelemetry asks libraries to do. Your app sets up the SDK
and its exporters. Without them, the hooks record nothing and cost next to nothing.

## Hooks

- [`OtelMetricsHook`](metrics.md): counts and durations.
- [`OtelSpanEventsHook`](span-events.md): the calls in a trace.
