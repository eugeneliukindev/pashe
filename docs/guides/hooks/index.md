# Hooks

A cache tells its hooks how it answered each call, and about each error it worked around.

## Which hook to take

| You have | Take | See |
| --- | --- | --- |
| logs only | `LoggingHook`: without it, nobody sees a backend that's down | [Logging](ready-hooks.md#logginghook) |
| Prometheus | `PrometheusMetricsHook` | [Prometheus](ready-hooks.md#prometheusmetricshook) |
| OpenTelemetry | `OtelMetricsHook`, and `OtelSpanEventsHook` for traces | [OpenTelemetry](opentelemetry.md) |
| Sentry | `SentryHook` | [Sentry](ready-hooks.md#sentryhook) |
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

## Events

A cache calls [`on_call`][pashe.hooks.Hook.on_call] for every call and
[`on_error`][pashe.hooks.Hook.on_error] for every error it works around. A rate limit calls
[`on_rate_limit`][pashe.hooks.Hook.on_rate_limit]. A near cache calls
[`on_near_read`][pashe.hooks.Hook.on_near_read] and `on_near_flush`. A circuit breaker calls
[`on_circuit`][pashe.hooks.Hook.on_circuit].

### `Outcome`

`on_call` gets an [`Outcome`][pashe.hooks.Outcome], one per call, or per key of a batch:

| Field | What it is |
| --- | --- |
| `name` | the function, such as `app.users.get_user`, or the name of `cache.values` |
| `key` | the key, with the prefix of the cache |
| `status` | a [`CacheStatus`][pashe.hooks.CacheStatus]: [every answer a call can get](../../concepts.md#every-answer-a-call-can-get) |
| `load_seconds` | how long the function ran; 0 when it didn't |
| `fresh_seconds_left` | how long the result stays fresh, negative for a stale one; `None` when none is stored |
| `tags` | the tags of the call |
| `stale_while_revalidate_seconds` | `Stale.while_revalidate` of the function |
| `stale_if_error_seconds` | `Stale.if_error` of the function |

### `Failure`

`on_error` gets a [`Failure`][pashe.hooks.Failure]: the `error`, the `key`, and the `operation`, an
[`Operation`][pashe.hooks.Operation]:

| `Operation` | What the cache was doing | What it did instead |
| --- | --- | --- |
| `GET`, `GET_MANY` | reading the backend | asked the fallback, then ran the function |
| `SET`, `SET_MANY` | writing to the backend | stored in the fallback, or nothing |
| `FALLBACK_GET`, `FALLBACK_SET` | reading or writing the fallback | went on without it |
| `LOAD_LOCK`, `REFRESH_LOCK` | taking a lock of a load or of a refresh | loaded without it |
| `RELEASE_LOCK` | releasing a lock | it ends with its TTL |
| `ENCODE` | turning a result into bytes | didn't store it |
| `DECODE` | reading a stored result | a miss |
| `TTL` | computing the TTL from the result | didn't store it |
| `LOAD` | running the function | a stale result answered |
| `REFRESH` | refreshing in the background | the old result stays |
| `INVALIDATE` | invalidating after a write, by `@cache.invalidates` | results stay until their TTL ends |
| `PUBLISH` | telling other near caches | their copies stay up to `local_ttl` |
| `LISTEN` | listening to the bus | dropped every copy, and listens again |
| `RATE_LIMIT` | counting a call | let it through |
| `RATE_LIMIT_REFUSAL` | writing what a refused call leaves | refused it all the same |

### Other events

| Event | Field | What it is |
| --- | --- | --- |
| [`RateLimitDecision`][pashe.hooks.RateLimitDecision] | `key` | what the limit counts |
| | `allowed` | whether the call went through |
| [`NearRead`][pashe.hooks.NearRead] | `from_local` | how many keys its copies answered |
| | `from_shared` | how many it read from the shared backend |
| [`Circuit`][pashe.hooks.Circuit] | `open` | whether the breaker opened or closed |
| | `failures` | the failures in a row that opened it |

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
[Near cache](#near-cache).

### Errors of a hook

A cache doesn't catch what its hooks raise. Such an error is a bug in the hook, and it fails
the call it was raised in.

## Ready hooks

pashe comes with ready hooks: [`LoggingHook`](ready-hooks.md#logginghook) for errors,
[OpenTelemetry](opentelemetry.md) and
[`PrometheusMetricsHook`](ready-hooks.md#prometheusmetricshook) for metrics, and the
`CacheHeadersHook` of [`CacheHeadersMiddleware`](../http/cache-headers/index.md).
A hit ratio with no metrics server, for development and tests, is a
[`StatsHook`](ready-hooks.md#statshook).

## Near cache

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
