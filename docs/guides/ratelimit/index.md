# RateLimiter

You want each client to make at most so many calls, however many processes serve them.
[`RateLimiter`][pashe.RateLimiter], from `pashe`, counts calls for a key in a backend, so every
process that uses it shares the count. Calls over the limit get
[`RateLimitedError`][pashe.errors.RateLimitedError]. [`AsyncRateLimiter`][pashe.AsyncRateLimiter]
is the async side.

!!! abstract "API Reference"

    [`RateLimiter`][pashe.RateLimiter] -
    [`SlidingWindow`][pashe.ratelimit.SlidingWindow] -
    [`FixedWindow`][pashe.ratelimit.FixedWindow] -
    [`RateLimitState`][pashe.ratelimit.RateLimitState]

The counters don't mix with a cache's entries, even over the same backend and `prefix`. The
limiter doesn't close anything: the backend belongs to whoever created it.

!!! info "Where it works"

    In the backend. Over Redis that's every process on every machine, over SQLite every process
    on one machine, and over memory one process. See
    [Where each feature works](../operations/choosing.md#where-each-feature-works).

## Which call to take

- [`count`](count.md): one call, by hand.
- [`limited`](limited.md): every call of a function.
- [`cost`](cost.md): a call that counts as several.
- [`fail_open`](fail-open.md): what happens when the backend fails.

## Which limit to take

| You have | Take | See |
| --- | --- | --- |
| a limit such as "100 a minute", even across window edges | `SlidingWindow`, such as `SlidingWindow.per_minute(100)` | [`SlidingWindow`](sliding-window.md) |
| a limit that bans for a while once someone goes over it, such as logins | `FixedWindow(..., ban_for=...)` | [`FixedWindow`](fixed-window.md) |
| a limit for a whole ASGI application | `RateLimitMiddleware` from `pashe.asgi` | [`RateLimitMiddleware`](../http/rate-limit.md) |
| a limit for a FastAPI route, per current user | `rate_limit` from `pashe.contrib.fastapi` | [FastAPI](../frameworks/asgi/fastapi.md) |

## Counters

Each limit has its own counters, named by the key and the limit. Say one address has two limits:
10 calls a minute and 100 an hour. They count separately, and a call passes only when both let it.
If you use the same limit in two places with the same key, they share counters.

## Bursts

A limit is checked in a few calls to the backend, not at once:

1. A sliding window adds the call to its counter, reads the last window, and takes the call back if
   it's over the limit.
2. A fixed window adds the call, then reads or sets the time left.

In between, other processes already see the call counted. So under a burst right at the limit, a few
calls may be refused that a single check would let through. Calls over the limit never get through.

## HTTP requests

[`RateLimitMiddleware`](../http/rate-limit.md) limits an application or a route, and
[`rate_limit`](../frameworks/asgi/fastapi.md) a route of FastAPI.
