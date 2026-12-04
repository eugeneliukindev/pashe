# OpenTelemetry spans

A trace of a request doesn't show which of its calls the cache answered.
[`OpenTelemetrySpanEventsHook`][pashe.contrib.opentelemetry.OpenTelemetrySpanEventsHook] adds every cached call to the
current span.

!!! note ""

    Needs the [`opentelemetry` extra](../../installation.md#metrics-and-errors), and the
    [SDK](opentelemetry-metrics.md#sdk) in your app.

## Basic usage

Give the hook to the cache:

=== "Sync"

    ```python hl_lines="3-5 7-8"
    --8<-- "observability/opentelemetry_span_events_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-5 7-8"
    --8<-- "observability/opentelemetry_span_events_async.py"
    ```

## How it works

Each call is a `pashe.call` event of the span. The
event holds the function, the key, the status, and how long the result stays fresh, as
`pashe.fresh_seconds_left`. Every error the cache worked around becomes an exception event. So a trace
shows which calls in a request the cache answered. The span keeps its status, since the cache did
answer.

!!! warning "The events hold the key"

    If a key template holds personal data, use a digest, such as `{email:hmac}`. The trace goes
    to whatever service stores your traces.
