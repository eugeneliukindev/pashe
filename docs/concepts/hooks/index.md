# Hooks

```python
from pashe.hooks import Failure, Hook, Outcome
```

[`Hook`][pashe.hooks.Hook] hears how a cache answered each call, and about each error it worked around.

## Which hook to take

| You have | Take | See |
| --- | --- | --- |
| logs only | `LoggingHook`: without it, nobody sees a backend that's down | [LoggingHook](logging.md) |
| Prometheus | `PrometheusMetricsHook` | [PrometheusMetricsHook](prometheus.md) |
| OpenTelemetry | `OtelMetricsHook` | [OtelMetricsHook](otel-metrics.md) |
| traces of OpenTelemetry | `OtelSpanEventsHook` | [OtelSpanEventsHook](otel-span-events.md) |
| development, or a test | `StatsHook` | [StatsHook](stats.md) |
| Sentry | `SentryHook` | [SentryHook](sentry.md) |
| HTTP caches in front of you, a CDN or a browser | `CacheHeadersMiddleware` | [CacheHeadersMiddleware](../../integrations/asgi/cache-headers/index.md) |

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

| Name | What it is |
| --- | --- |
| [`on_call`](#outcome) | a call was answered: gets an `Outcome` |
| [`on_error`](#failure) | an error was worked around: gets a `Failure` |
| [`on_rate_limit`](#ratelimitdecision) | a limit decided of a call: gets a `RateLimitDecision` |
| [`on_near_read`](#nearread) | a near cache read: gets a `NearRead` |
| [`on_near_flush`](../backends/near-cache-backend/index.md#on_near_flush) | a near cache dropped every copy |
| [`on_circuit`](#circuit) | a breaker opened or closed: gets a `Circuit` |

## `Outcome`

`on_call` gets an [`Outcome`][pashe.hooks.Outcome], one per call, or per key of a batch. Its `status` is a
[`CacheStatus`][pashe.hooks.CacheStatus]: [every answer a call can get](../../concepts.md#every-answer-a-call-can-get).

## `Failure`

`on_error` gets a [`Failure`][pashe.hooks.Failure]. Its `operation` is an
[`Operation`][pashe.hooks.Operation], which tells what the cache was doing, and what it did instead.

## `RateLimitDecision`

`on_rate_limit` gets a [`RateLimitDecision`][pashe.hooks.RateLimitDecision] of every call a [limit](../rate-limiter/index.md)
counted: its `key`, and whether it was `allowed`.

## `NearRead`

`on_near_read` gets a [`NearRead`][pashe.hooks.NearRead] of every read of a
[near cache](../backends/near-cache-backend/index.md#hooks): how many keys its copies answered, `from_local`, and how many it
read from the shared backend, `from_shared`.

## `Circuit`

`on_circuit` gets a [`Circuit`][pashe.hooks.Circuit] when a [breaker](../backends/circuit-breaker/index.md) opens or closes: whether it is
`open`, and the `failures` in a row that opened it.

## Labels

Which fields make good metric labels? The ones with only a few values: a
[`RateLimitDecision`][pashe.hooks.RateLimitDecision]'s `label`, a
[`NearRead`][pashe.hooks.NearRead]'s `sources` and a [`Circuit`][pashe.hooks.Circuit]'s `state`.
An [`Outcome`][pashe.hooks.Outcome]'s `name`, such as `app.users.get_user`, is the same for
every call to it, so it's a label too. The key isn't: keep it out of labels. A
[`Failure`][pashe.hooks.Failure]'s operation, such as `get` or `publish`, says what the cache was
doing. Its `error_type`, such as `httpx.ConnectError` for a function that failed, is a label too.

## Errors of a hook

A cache doesn't catch what its hooks raise. Such an error is a bug in the hook, and it fails
the call it was raised in.
