# RateLimiter

[`RateLimiter`][pashe.RateLimiter] limits how many calls a client makes, however many processes serve it.

## Basic usage

A limiter counts in a backend. Make it over the one every process shares:

=== "Sync"

    ```python
    from pashe import RateLimiter
    from pashe.backends import SQLiteBackend

    limiter = RateLimiter(SQLiteBackend("limits.db"))  # every process of this machine
    ```

=== "Async"

    ```python
    from pashe import AsyncRateLimiter
    from pashe.backends import AsyncSQLiteBackend

    limiter = AsyncRateLimiter(AsyncSQLiteBackend("limits.db"))  # every process of this machine
    ```

Put a limit on a function. The `key` says who is limited:

=== "Sync"

    ```python
    @limiter.limited(SlidingWindow.per_minute(2), key="report:{user}")
    def build_report(user: str) -> int:
        row = fetch_one("SELECT sum(total) AS total FROM orders")
        return row["total"]
    ```

=== "Async"

    ```python
    @limiter.limited(SlidingWindow.per_minute(2), key="report:{user}")
    async def build_report(user: str) -> int:
        row = await fetch_one("SELECT sum(total) AS total FROM orders")
        return row["total"]
    ```

Two calls a minute get through, and the third gets [`RateLimitedError`][pashe.errors.RateLimitedError]. Another user
has a count of their own:

=== "Sync"

    ```python
    build_report("ada")  # 1 of 2 left
    build_report("ada")  # 0 of 2 left
    build_report("ada")  # raises RateLimitedError
    build_report("bob")  # 1 of 2 left
    ```

=== "Async"

    ```python
    await build_report("ada")  # 1 of 2 left
    await build_report("ada")  # 0 of 2 left
    await build_report("ada")  # raises RateLimitedError
    await build_report("bob")  # 1 of 2 left
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="31"
        --8<-- "locks_and_rate_limits/limited_sync.py"

        --8<-- "locks_and_rate_limits/limited_sync.use"
        ```

    === "Async"

        ```python hl_lines="34"
        --8<-- "locks_and_rate_limits/limited_async.py"

        --8<-- "locks_and_rate_limits/limited_async.use"
        ```

The counters don't mix with a cache's entries, even over the same backend and `prefix`. The limiter closes nothing:
the backend belongs to whoever made it.

## Parameters

| Name | What it is |
| --- | --- |
| [`backend`](#where-it-works) | where the counters live |
| `prefix`, `hooks`, `key_secret` | as of [`Cache`](cache/index.md#parameters) |
| `limit` | a [`SlidingWindow`](#slidingwindow) or a [`FixedWindow`](#fixedwindow) |
| `key` | who is limited |
| [`cost`](#cost) | how many calls it counts as |
| [`fail_open`](#fail_open) | lets calls through a failing backend |

## Methods

| Name | What it is |
| --- | --- |
| [`count`](#count) | counts one call, by hand |
| [`limited`](#limited) | counts every call of a function |

## `count`

[`limiter.count`][pashe.RateLimiter.count] counts one call for a key you choose, such as a client's address.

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

`count` returns a [`RateLimitState`][pashe.ratelimit.RateLimitState], what is left of the limit.
It's `None` when the backend failed, and the call got through uncounted.

## `limited`

[`@limiter.limited`][pashe.RateLimiter.limited] counts every call of a function. Its
[`key`][pashe.RateLimiter.limited(key)] is a template over the arguments, the same as for `@cache`. Without a key, the
function has one counter for all calls.

As in [Basic usage](#basic-usage), it raises before your function runs.

## `cost`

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

## `SlidingWindow`

[`SlidingWindow`][pashe.ratelimit.SlidingWindow] limits the calls in any span of time.
About `calls` calls pass in any span of
`per` seconds, even across the boundary between two windows.

Refused calls aren't counted. So a client that keeps calling over the limit gets through again as
soon as the span has room.

`per_second`, `per_minute` and `per_hour` set `per` for you: `SlidingWindow.per_minute(100)`.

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

It takes `calls` and `per`, the seconds. `per_second`, `per_minute` and `per_hour` set
`per` for you.

## `FixedWindow`

[`FixedWindow`][pashe.ratelimit.FixedWindow] bans a client that goes over.
Want a client who goes over to wait longer? Here,
`calls` calls pass per window, and the window starts with the first call. The first call over the
limit blocks the key for `ban_for`. If you don't set `ban_for`, the ban lasts as long as the
window.

`per_second`, `per_minute` and `per_hour` set `per` for you: `FixedWindow.per_minute(5, ban_for=300)`.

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

It takes `calls`, `per`, the seconds, and `ban_for`, how long a client over the limit is refused: as long as the window
by default.

## Several limits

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

## Where it works

In the backend. Over Redis that's every process on every machine, over SQLite every process on one machine, and over
memory one process. See [Where each feature works](../choosing.md#where-each-feature-works).

## HTTP requests

[`RateLimitMiddleware`](../integrations/rate-limit.md) limits an application or a route, and
[`rate_limit`](../integrations/fastapi.md) a route of FastAPI.

## Which limit to take

| You have | Take | See |
| --- | --- | --- |
| a limit such as "100 a minute", even across window edges | `SlidingWindow`, such as `SlidingWindow.per_minute(100)` | [`SlidingWindow`](#slidingwindow) |
| a limit that bans for a while once someone goes over it, such as logins | `FixedWindow(..., ban_for=...)` | [`FixedWindow`](#fixedwindow) |
| a limit for a whole ASGI application | `RateLimitMiddleware` from `pashe.asgi` | [`RateLimitMiddleware`](../integrations/rate-limit.md) |
| a limit for a FastAPI route, per current user | `rate_limit` from `pashe.contrib.fastapi` | [FastAPI](../integrations/fastapi.md) |
