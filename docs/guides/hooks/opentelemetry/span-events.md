# OtelSpanEventsHook

`OtelSpanEventsHook` adds every cached call to the current span as a `pashe.call` event. The
event holds the function, the key, the status, and how long the result stays fresh, as
`pashe.fresh_seconds_left`. Every error the cache worked around becomes an exception event. So a trace
shows which calls in a request the cache answered. The span keeps its status, since the cache did
answer.

!!! abstract "API Reference"

    [`OtelSpanEventsHook`][pashe.contrib.opentelemetry.OtelSpanEventsHook]

!!! warning "The events hold the key"

    If a key template holds personal data, use a digest, such as `{email:hmac}`. The trace goes
    to whatever service stores your traces.
