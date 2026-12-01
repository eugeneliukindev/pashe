# Hooks

[`Hook`][pashe.hooks.Hook] hears how a cache answered each call, and about each error it worked around.

## Basic usage

To write a hook, subclass it and override the methods you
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

## Methods

- [`on_call()`][pashe.hooks.Hook.on_call]: a call was answered. See [Outcome](events.md#outcome).
- [`on_error()`][pashe.hooks.Hook.on_error]: an error was worked around. See [Failure](events.md#failure).
- [`on_rate_limit()`][pashe.hooks.Hook.on_rate_limit]: a limit decided of a call.
- [`on_near_read()`][pashe.hooks.Hook.on_near_read]: a near cache read. See [Near cache](near-cache.md).
- [`on_near_flush()`][pashe.hooks.Hook.on_near_flush]: a near cache dropped every copy. See [Near
  cache](near-cache.md#on_near_flush).
- [`on_circuit()`][pashe.hooks.Hook.on_circuit]: a breaker opened or closed.

## Which hook to take

| You have | Take | See |
| --- | --- | --- |
| logs only | `LoggingHook`: without it, nobody sees a backend that's down | [Logging](logging.md) |
| Prometheus | `PrometheusMetricsHook` | [Prometheus](prometheus.md) |
| OpenTelemetry | `OtelMetricsHook`, and `OtelSpanEventsHook` for traces | [OpenTelemetry](opentelemetry.md) |
| Sentry | `SentryHook` | [Sentry](sentry.md) |
| HTTP caches in front of you, a CDN or a browser | `CacheHeadersMiddleware` | [CacheHeadersMiddleware](../http/cache-headers.md) |
