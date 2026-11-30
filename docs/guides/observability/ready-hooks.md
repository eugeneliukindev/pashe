# Ready hooks

pashe has hooks for logs, stats, Prometheus and Sentry. [OpenTelemetry](opentelemetry.md) has a page
of its own.

## LoggingHook

When its backend fails, a cache calls the function and raises nothing. That's good for your
users, but it means nobody notices a backend that's down. Give the cache a
[`LoggingHook`][pashe.hooks.LoggingHook], or your own `on_error`.

=== "Sync"

    ```python hl_lines="7-8"
    --8<-- "observability/logging_hook_sync.py"
    ```

=== "Async"

    ```python hl_lines="7-8"
    --8<-- "observability/logging_hook_async.py"
    ```

### Records

It logs every error the cache works around as a warning, with the traceback. It writes to the
`pashe` logger, or to the [`logger`][pashe.hooks.LoggingHook(logger)] you pass. Each record has the
extra fields `pashe_operation` and `pashe_key`, for structured logs. Without the hook, pashe logs
nothing.

### Many warnings

Every cached call hits the backend that's down, so every call logs a warning. Filter or
rate-limit them in your app's logging, or count them with metrics instead.

## StatsHook

You want to know whether the cache works: how many calls hit it? In production, metrics answer
that: see [OpenTelemetry](opentelemetry.md) and [Prometheus](#prometheusmetricshook). In development or in
a test, a [`StatsHook`][pashe.hooks.StatsHook] is enough:

=== "Sync"

    ```python hl_lines="5-6 17"
    --8<-- "observability/stats_sync.py"
    ```

=== "Async"

    ```python hl_lines="5-6 17"
    --8<-- "observability/stats_async.py"
    ```

### Counts

[`stats()`][pashe.hooks.StatsHook.stats] returns a copy of the counts by function, each a
[`CallStats`][pashe.hooks.CallStats]: how many calls each status answered, and the share answered
without a load. A stale answer counts as a hit, since the function didn't run. `clear()` forgets
the counts, as between two tests.

### Scope

The counts live in this process. That's what you want in a test, and why production needs
metrics instead.

## PrometheusMetricsHook

[`PrometheusMetricsHook`][pashe.contrib.prometheus.PrometheusMetricsHook], from the `prometheus`
extra, records the same metrics as [OpenTelemetry](opentelemetry.md#metrics) through
`prometheus_client`, with the names from the Prometheus column.

=== "Sync"

    ```python hl_lines="6-7"
    --8<-- "observability/prometheus_sync.py"
    ```

=== "Async"

    ```python hl_lines="6-7"
    --8<-- "observability/prometheus_async.py"
    ```

### Registry

Make one hook per registry and give it to every cache and every near cache. A second hook on the
same registry raises a `prometheus_client` `ValueError`, because its metrics are there already.
To use a separate registry, as tests do, pass it to
[`registry`][pashe.contrib.prometheus.PrometheusMetricsHook(registry)]. The load histogram uses
the default `prometheus_client` buckets.

## SentryHook

[`SentryHook`][pashe.contrib.sentry.SentryHook], from the `sentry` extra, leaves every error a
cache works around as a breadcrumb in Sentry.

=== "Sync"

    ```python hl_lines="6"
    --8<-- "observability/sentry_sync.py"
    ```

=== "Async"

    ```python hl_lines="6"
    --8<-- "observability/sentry_async.py"
    ```

### Breadcrumbs

Such an error, like a backend that's down, raises nothing: the call is still answered. So no
Sentry event would ever show it. As a breadcrumb, it shows up in the next event your app sends,
such as the request's error, with `pashe.operation` and `error.type`:

| Breadcrumb | Value |
| --- | --- |
| category | `pashe` |
| level | `warning` |
| message | `get: pashe.errors.BackendError` |
| data | `{"pashe.operation": "get", "error.type": "pashe.errors.BackendError"}` |

The call's key and the error's text are left out, since either one may name a user.

### Events

Turn on [`capture_errors`][pashe.contrib.sentry.SentryHook(capture_errors)], and it also sends
every such error as its own event. Leave it off unless you need it. While a backend is down,
every cached call would send one, and an [error metric](#prometheusmetricshook) shows the same thing for
free.

Next: [OpenTelemetry](opentelemetry.md).
