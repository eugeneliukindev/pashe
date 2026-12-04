# Observability

```python
from pashe.hooks import ErrorEvent, Hook, CallEvent
```

[`Hook`][pashe.hooks.Hook] hears how a cache answered each call, and about each error it worked around.

## Basic usage

To write a hook, subclass it and override the methods you need. A cache calls its hooks in list order, in the same
task or thread as the call.

=== "Sync"

    ```python hl_lines="4-6 40 43"
    --8<-- "observability/hooks_sync.py"

    --8<-- "observability/hooks_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 43 46"
    --8<-- "observability/hooks_async.py"

    --8<-- "observability/hooks_async.use"
    ```

!!! tip

    Override only the methods you need. The others do nothing, so your hook keeps working when pashe adds new events.

## Hear of each call

`on_call` gets an [`CallEvent`][pashe.hooks.CallEvent], one per call, or per key of a batch. Its `status` is a
[`CacheStatus`][pashe.hooks.CacheStatus]: [every answer a call can get](../../concepts.md#every-answer-a-call-can-get).

## Hear of errors

`on_error` gets a [`ErrorEvent`][pashe.hooks.ErrorEvent]. Its `operation` is an
[`Operation`][pashe.hooks.Operation], which tells what the cache was doing, and what it did instead.

## Hear of rate limits

`on_rate_limit` gets a [`RateLimitEvent`][pashe.hooks.RateLimitEvent] of every call a [limit](../rate-limiter/index.md)
counted: its `key`, and whether it was `allowed`.

## Hear of a near cache

`on_near_read` gets a [`NearReadEvent`][pashe.hooks.NearReadEvent] of every read of a
[near cache](../backends/near-cache-backend/index.md#count-the-reads-from-memory): how many keys its copies answered,
`from_local`, and how many it read from the shared backend, `from_shared`.

[`on_near_clear`](../backends/near-cache-backend/index.md#when-every-copy-goes) hears that a near cache dropped every copy. Its
[`NearClearEvent`][pashe.hooks.NearClearEvent] has no fields yet: one added later reaches your hook with no change to
it.

## Hear of a breaker

`on_circuit` gets a [`CircuitEvent`][pashe.hooks.CircuitEvent] when a [breaker](../breakers/circuit-breaker.md) opens or
closes: whether it is `open`, and the `failures` in a row that opened it.

## Labels

Which fields make good metric labels? The ones with only a few values:

- a [`CallEvent`][pashe.hooks.CallEvent]'s `name`, such as `app.users.get_user`, the same for every call to it;
- an [`ErrorEvent`][pashe.hooks.ErrorEvent]'s `operation`, such as `get` or `publish`, and its `error_type`, such as
  `httpx.ConnectError` for a function that failed;
- a [`RateLimitEvent`][pashe.hooks.RateLimitEvent]'s `label`;
- a [`NearReadEvent`][pashe.hooks.NearReadEvent]'s `sources`;
- a [`CircuitEvent`][pashe.hooks.CircuitEvent]'s `state`.

!!! warning "Keep the key out of labels"

    Each key would make a series of its own.

## When a hook raises

!!! warning "A cache doesn't catch what its hooks raise"

    Such an error is a bug in the hook, and it fails the call it was raised in. When the call fails anyway, your
    function's error still reaches you, with the hook's error in its notes.

## Choosing a hook

- Logs only: [`LoggingHook`](logging.md). Without a hook, nobody sees a backend that's down.
- Prometheus: [`PrometheusMetricsHook`](prometheus.md).
- OpenTelemetry: [`OpenTelemetryMetricsHook`](opentelemetry-metrics.md).
- Traces of OpenTelemetry: [`OpenTelemetrySpanEventsHook`](opentelemetry-span-events.md).
- Development, or a test: [`StatsHook`](stats.md).
- Sentry: [`SentryHook`](sentry.md).
- HTTP caches in front of you, a CDN or a browser:
  [`CacheHeadersMiddleware`](../../integrations/http-caching/cache-headers.md).
