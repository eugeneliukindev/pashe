# OtelSpanEventsHook

```python
from pashe.contrib.opentelemetry import OtelSpanEventsHook
```

[`OtelSpanEventsHook`][pashe.contrib.opentelemetry.OtelSpanEventsHook] adds every cached call to the current span.

Needs: the `opentelemetry` extra, and the [SDK](otel-metrics.md#sdk) in your app.

## Basic usage

=== "Sync"

    ```python hl_lines="8"
    --8<-- "observability/otel_span_events_sync.py"
    ```

=== "Async"

    ```python hl_lines="8"
    --8<-- "observability/otel_span_events_async.py"
    ```

Each call is a `pashe.call` event of the span. The
event holds the function, the key, the status, and how long the result stays fresh, as
`pashe.fresh_seconds_left`. Every error the cache worked around becomes an exception event. So a trace
shows which calls in a request the cache answered. The span keeps its status, since the cache did
answer.

!!! warning "The events hold the key"

    If a key template holds personal data, use a digest, such as `{email:hmac}`. The trace goes
    to whatever service stores your traces.
