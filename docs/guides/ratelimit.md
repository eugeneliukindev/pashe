# Rate limits

You want each client to make at most so many calls, however many processes serve them.
[`RateLimiter`][pashe.RateLimiter], from `pashe`, counts calls for a key in a backend, so every
process that uses it shares the count. Calls over the limit get
[`RateLimitedError`][pashe.errors.RateLimitedError]. [`AsyncRateLimiter`][pashe.AsyncRateLimiter]
is the async side.

The counters don't mix with a cache's entries, even over the same backend and `prefix`. The
limiter doesn't close anything: the backend belongs to whoever created it.

!!! info "Where it works"

    In the backend. Over Redis that's every process on every machine, over SQLite every process
    on one machine, and over memory one process. See
    [Where each feature works](operations/choosing.md#where-each-feature-works).

## Which limit to take

| You have | Take | See |
| --- | --- | --- |
| a limit such as "100 a minute", even across window edges | `SlidingWindow`, such as `SlidingWindow.per_minute(100)` | [`SlidingWindow`](#slidingwindow) |
| a limit that bans for a while once someone goes over it, such as logins | `FixedWindow(..., ban_for=...)` | [`FixedWindow`](#fixedwindow) |
| a limit for a whole ASGI application | `RateLimitMiddleware` from `pashe.asgi` | [`RateLimitMiddleware`](http/rate-limit.md) |
| a limit for a FastAPI route, per current user | `rate_limit` from `pashe.contrib.fastapi` | [FastAPI](frameworks/fastapi.md) |

## `count` and `limited`

[`limiter.count`][pashe.RateLimiter.count] counts one call for a key you choose, such as a
client's address. [`@limiter.limited`][pashe.RateLimiter.limited] counts every call of a function.
Its [`key`][pashe.RateLimiter.limited(key)] is a template over the arguments, the same as for
`@cache`. Without a key, the function has one counter for all calls.

=== "Sync"

    ```python hl_lines="35 42"
    --8<-- "locks_and_rate_limits/rate_limit_sync.py"


    --8<-- "locks_and_rate_limits/rate_limit_sync.use"
    ```

=== "Async"

    ```python hl_lines="39 46"
    --8<-- "locks_and_rate_limits/rate_limit_async.py"


    --8<-- "locks_and_rate_limits/rate_limit_async.use"
    ```

A call over the limit raises `RateLimitedError`. Its `retry_after_seconds` is what you put in a
`Retry-After` header.

### `RateLimitState`

`count` returns a [`RateLimitState`][pashe.ratelimit.RateLimitState], what is left of the limit:

| Field | What it is |
| --- | --- |
| `calls` | how many calls the limit allows per window |
| `remaining` | how many more pass now |
| `reset_after_seconds` | seconds until the current window ends |

It's `None` when the backend failed, and the call got through uncounted.

### Counters

Each limit has its own counters, named by the key and the limit. Say one address has two limits:
10 calls a minute and 100 an hour. They count separately, and a call passes only when both let it.
If you use the same limit in two places with the same key, they share counters.

### Bursts

A limit is checked in a few calls to the backend, not at once:

1. A sliding window adds the call to its counter, reads the last window, and takes the call back if
   it's over the limit.
2. A fixed window adds the call, then reads or sets the time left.

In between, other processes already see the call counted. So under a burst right at the limit, a few
calls may be refused that a single check would let through. Calls over the limit never get through.

### `cost`

Some calls cost your source more than others, such as an exact search. Give such a call a
[`cost`][pashe.RateLimiter.count(cost)], and it counts as that many calls.
When every call of a function is heavy, give the [`cost`][pashe.RateLimiter.limited(cost)] to
`@limiter.limited`.

=== "Sync"

    ```python hl_lines="32 36"
    --8<-- "locks_and_rate_limits/cost_sync.py"


    --8<-- "locks_and_rate_limits/cost_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 40"
    --8<-- "locks_and_rate_limits/cost_async.py"


    --8<-- "locks_and_rate_limits/cost_async.use"
    ```

## Limits

Both let three calls through. They differ in what comes after:

=== "SlidingWindow"

    Refused calls pass again as soon as the span has room.

    === "Sync"

        ```python hl_lines="27 32"
        --8<-- "locks_and_rate_limits/sliding_window_sync.py"


        --8<-- "locks_and_rate_limits/sliding_window_sync.use"
        ```

    === "Async"

        ```python hl_lines="31 36"
        --8<-- "locks_and_rate_limits/sliding_window_async.py"


        --8<-- "locks_and_rate_limits/sliding_window_async.use"
        ```

=== "FixedWindow"

    The call over the limit bans the key, here for five minutes.

    === "Sync"

        ```python hl_lines="27 32"
        --8<-- "locks_and_rate_limits/fixed_window_sync.py"


        --8<-- "locks_and_rate_limits/fixed_window_sync.use"
        ```

    === "Async"

        ```python hl_lines="31 36"
        --8<-- "locks_and_rate_limits/fixed_window_async.py"


        --8<-- "locks_and_rate_limits/fixed_window_async.use"
        ```

### `SlidingWindow`

With [`SlidingWindow`][pashe.ratelimit.SlidingWindow], about `calls` calls pass in any span of
`per` seconds, even across the boundary between two windows.

Refused calls aren't counted. So a client that keeps calling over the limit gets through again as
soon as the span has room.

### `FixedWindow`

Want a client who goes over to wait longer? With [`FixedWindow`][pashe.ratelimit.FixedWindow],
`calls` calls pass per window, and the window starts with the first call. The first call over the
limit blocks the key for `ban_for`. If you don't set `ban_for`, the ban lasts as long as the
window.

### Parameters of a limit

| Parameter | What it is |
| --- | --- |
| [`calls`][pashe.ratelimit.SlidingWindow(calls)] | how many calls pass |
| [`per`][pashe.ratelimit.SlidingWindow(per)] | in how many seconds |
| [`ban_for`][pashe.ratelimit.FixedWindow(ban_for)] | of a `FixedWindow`: how long a key over the limit is refused; as long as `per` by default |

`per_second`, `per_minute` and `per_hour` of both classes set `per` for you: `SlidingWindow.per_minute(100)`.

## Parameters of `RateLimiter`

| Parameter | What it is |
| --- | --- |
| [`backend`][pashe.RateLimiter(backend)] | where the counters live, so which processes share them |
| [`prefix`][pashe.RateLimiter(prefix)] | goes before every counter |
| [`hooks`][pashe.RateLimiter(hooks)] | hear every decision, and the errors calls were let through for |
| [`key_secret`][pashe.RateLimiter(key_secret)] | the secret of `{name:hmac}` in the keys of `limited` |
| [`clock`][pashe.RateLimiter(clock)] | seconds of the Unix time; for tests |

## HTTP requests

[`RateLimitMiddleware`](http/rate-limit.md) limits an application or a route, and
[`rate_limit`](frameworks/fastapi.md) a route of FastAPI.

## `fail_open`

When the backend fails, the call gets through uncounted, and the error goes to `on_error` with
`Operation.RATE_LIMIT`. A broken rate limit shouldn't take your service down.

A call already over the limit is refused all the same, even when the backend fails right after
the count: when pashe can't take back the count of a refused call, or can't start the ban of a
`FixedWindow`. That error goes to `on_error` with `Operation.RATE_LIMIT_REFUSAL`.

### Fail closed

When a limit guards against abuse, such as for logins or password resets, you want it to fail
closed. Turn [`fail_open`][pashe.RateLimiter.count(fail_open)] off, and a failing backend raises
[`BackendError`][pashe.errors.BackendError]. `@limiter.limited` takes
[`fail_open`][pashe.RateLimiter.limited(fail_open)] too.

=== "Sync"

    ```python hl_lines="39 43 49"
    --8<-- "locks_and_rate_limits/fail_open_sync.py"


    --8<-- "locks_and_rate_limits/fail_open_sync.use"
    ```

=== "Async"

    ```python hl_lines="41 45 51"
    --8<-- "locks_and_rate_limits/fail_open_async.py"


    --8<-- "locks_and_rate_limits/fail_open_async.use"
    ```

## Every option

=== "Sync"

    ```python
    --8<-- "locks_and_rate_limits/rate_limit_options_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "locks_and_rate_limits/rate_limit_options_async.py"
    ```
