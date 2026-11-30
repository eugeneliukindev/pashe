# Hooks

A cache tells its hooks how it answered each call, and about each error it worked around.

!!! abstract "API Reference"

    [`Hook`][pashe.hooks.Hook]

## Which hook to take

| You have | Take | See |
| --- | --- | --- |
| logs only | `LoggingHook`: without it, nobody sees a backend that's down | [Logging](logging.md) |
| Prometheus | `PrometheusMetricsHook` | [Prometheus](prometheus.md) |
| OpenTelemetry | `OtelMetricsHook`, and `OtelSpanEventsHook` for traces | [OpenTelemetry](opentelemetry/index.md) |
| Sentry | `SentryHook` | [Sentry](sentry.md) |
| HTTP caches in front of you, a CDN or a browser | `CacheHeadersMiddleware` | [CacheHeadersMiddleware](../http/cache-headers/index.md) |

## `Hook`

To write a hook, subclass [`Hook`][pashe.hooks.Hook] and override the methods you
need. The others do nothing, so your hook keeps working when pashe adds new events. A cache calls
its hooks in list order, in the same task or thread as the call.

=== "Sync"

    ```python hl_lines="40 43"
    --8<-- "observability/hooks_sync.py"


    --8<-- "observability/hooks_sync.use"
    ```

=== "Async"

    ```python hl_lines="46"
    --8<-- "observability/hooks_async.py"


    --8<-- "observability/hooks_async.use"
    ```
