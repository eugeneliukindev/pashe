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

- [`on_call()`][pashe.hooks.Hook.on_call]: a call was answered. See [Outcome](#outcome).
- [`on_error()`][pashe.hooks.Hook.on_error]: an error was worked around. See [Failure](#failure).
- [`on_rate_limit()`][pashe.hooks.Hook.on_rate_limit]: a limit decided of a call.
- [`on_near_read()`][pashe.hooks.Hook.on_near_read]: a near cache read. See [Near cache](#of-a-near-cache).
- [`on_near_flush()`][pashe.hooks.Hook.on_near_flush]: a near cache dropped every copy. See [Near
  cache](#on_near_flush).
- [`on_circuit()`][pashe.hooks.Hook.on_circuit]: a breaker opened or closed.

## Which hook to take

| You have | Take | See |
| --- | --- | --- |
| logs only | `LoggingHook`: without it, nobody sees a backend that's down | [Logging](../integrations/logging.md) |
| Prometheus | `PrometheusMetricsHook` | [Prometheus](../integrations/prometheus.md) |
| OpenTelemetry | `OtelMetricsHook`, and `OtelSpanEventsHook` for traces | [OpenTelemetry](../integrations/opentelemetry.md) |
| Sentry | `SentryHook` | [Sentry](../integrations/sentry.md) |
| HTTP caches in front of you, a CDN or a browser | `CacheHeadersMiddleware` | [CacheHeadersMiddleware](../integrations/cache-headers.md) |

## Events

A cache calls [`on_call`][pashe.hooks.Hook.on_call] for every call and
[`on_error`][pashe.hooks.Hook.on_error] for every error it works around. A rate limit calls
[`on_rate_limit`][pashe.hooks.Hook.on_rate_limit]. A near cache calls
[`on_near_read`][pashe.hooks.Hook.on_near_read] and `on_near_flush`. A circuit breaker calls
[`on_circuit`][pashe.hooks.Hook.on_circuit].

### `Outcome`

`on_call` gets an [`Outcome`][pashe.hooks.Outcome], one per call, or per key of a batch. Its `status` is a
[`CacheStatus`][pashe.hooks.CacheStatus]: [every answer a call can get](../concepts.md#every-answer-a-call-can-get).

### `Failure`

`on_error` gets a [`Failure`][pashe.hooks.Failure]. Its `operation` is an
[`Operation`][pashe.hooks.Operation], which tells what the cache was doing, and what it did instead.

### Other events

A rate limit tells its [`RateLimitDecision`][pashe.hooks.RateLimitDecision], a near cache each
[`NearRead`][pashe.hooks.NearRead], and a breaker each [`Circuit`][pashe.hooks.Circuit] that opens or closes.

### Labels

Which fields make good metric labels? The ones with only a few values: a
[`RateLimitDecision`][pashe.hooks.RateLimitDecision]'s `label`, a
[`NearRead`][pashe.hooks.NearRead]'s `sources` and a [`Circuit`][pashe.hooks.Circuit]'s `state`.
An [`Outcome`][pashe.hooks.Outcome]'s `name`, such as `app.users.get_user`, is the same for
every call to it, so it's a label too. The key isn't: keep it out of labels. A
[`Failure`][pashe.hooks.Failure]'s operation, such as `get` or `publish`, says what the cache was
doing. Its `error_type`, such as `httpx.ConnectError` for a function that failed, is a label too.

A near cache is a backend, not a cache, so it takes its own hooks for its reads and flushes. Give
it the same hooks as the cache on top of it: see
[Near cache](#of-a-near-cache).

### Errors of a hook

A cache doesn't catch what its hooks raise. Such an error is a bug in the hook, and it fails
the call it was raised in.

## Counting in the process

[`StatsHook`][pashe.hooks.StatsHook] counts how calls were answered, in the process.
You want to know whether the cache works: how many calls hit it? In production, metrics answer
that: see [OpenTelemetry](../integrations/opentelemetry.md) and [Prometheus](../integrations/prometheus.md). In development or in
a test, this hook is enough.

=== "Sync"

    ```python hl_lines="29 32"
    --8<-- "observability/stats_sync.py"

    --8<-- "observability/stats_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "observability/stats_async.py"

    --8<-- "observability/stats_async.use"
    ```

### Methods

- [`stats()`][pashe.hooks.StatsHook.stats]: a copy of the counts. See [Counts](#counts).
- [`clear()`][pashe.hooks.StatsHook.clear]: forgets them, as between two tests.

### Counts

[`stats()`][pashe.hooks.StatsHook.stats] returns a copy of the counts by function, each a
[`CallStats`][pashe.hooks.CallStats]: how many calls each status answered, in `statuses`, all of them, in `calls`, and
the share answered without a load, in `hit_ratio`. A stale answer counts as a hit, since the function didn't
run. `clear()` forgets
the counts, as between two tests.

### Scope

The counts live in this process. That's what you want in a test, and why production needs
metrics instead.

## Of a near cache

[`NearCacheBackend`][pashe.backends.NearCacheBackend(hooks)] tells its hooks of its reads.
A near cache answers some reads from memory and sends the rest to the shared backend. Its hooks
tell you how many went each way.

=== "Sync"

    ```python hl_lines="14 16"
    --8<-- "backends/near_cache_hooks_sync.py"
    ```

=== "Async"

    ```python hl_lines="14 16"
    --8<-- "backends/near_cache_hooks_async.py"
    ```

Pass the cache's hooks to [`hooks`][pashe.backends.NearCacheBackend(hooks)], such as the metrics
from `pashe.contrib.opentelemetry`. A near cache with no hooks tells you nothing.

### `on_near_flush`

A near cache drops every copy when it starts listening to its bus, and again whenever bus messages
may have been lost. Each time, it calls [`on_near_flush`][pashe.hooks.Hook.on_near_flush].

### `Operation.LISTEN`

If an error other than a lost connection happens while the near cache follows its bus, such as a
`NOPERM` of Redis or a bug of your own bus, the near cache calls `on_error` with
[`Operation.LISTEN`][pashe.hooks.Operation], drops every copy, as one may be stale, and calls `on_near_flush`. A lost
connection is the bus's own: it reconnects and drops every copy. A hook that raises while the
near cache drops its copies is a bug of the hook: following the bus stops, and closing the near
cache raises the error.
