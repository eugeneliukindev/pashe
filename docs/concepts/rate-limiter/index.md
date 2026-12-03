# Rate limits

A client that calls too often wears down your service, or guesses passwords at a login.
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

        ```python hl_lines="4 28 31"
        --8<-- "locks_and_rate_limits/limited_sync.py"

        --8<-- "locks_and_rate_limits/limited_sync.use"
        ```

    === "Async"

        ```python hl_lines="6 34"
        --8<-- "locks_and_rate_limits/limited_async.py"

        --8<-- "locks_and_rate_limits/limited_async.use"
        ```

## Count a call

[`limiter.count`][pashe.RateLimiter.count] counts one call for a key you choose, such as a client's address.

=== "Sync"

    ```python hl_lines="6 35 42"
    --8<-- "locks_and_rate_limits/rate_limit_sync.py"

    --8<-- "locks_and_rate_limits/rate_limit_sync.use"
    ```

=== "Async"

    ```python hl_lines="7 39 46"
    --8<-- "locks_and_rate_limits/rate_limit_async.py"

    --8<-- "locks_and_rate_limits/rate_limit_async.use"
    ```

A call over the limit raises `RateLimitedError`. Its `retry_after_seconds` is what you put in a
`Retry-After` header.

The limit is a [`SlidingWindow`](sliding-window.md), a [`FixedWindow`](fixed-window.md), which bans a client over it,
or a [`TokenBucket`](token-bucket.md), which keeps a pace and allows a burst. The [`key`][pashe.RateLimiter.count(key)]
says who is limited, such as an address.

`count` returns a [`RateLimitState`][pashe.limits.RateLimitState], what is left of the limit.
It's `None` when the backend failed, and the call got through uncounted.

## Cost more for a heavy call

Some calls cost your source more than others, such as an exact search. Give such a call a
[`cost`][pashe.RateLimiter.count(cost)], and it counts as that many calls.
When every call of a function is heavy, give the [`cost`][pashe.RateLimiter.limited(cost)] to
`@limiter.limited`.

=== "Sync"

    ```python hl_lines="6 32 36"
    --8<-- "locks_and_rate_limits/cost_sync.py"

    --8<-- "locks_and_rate_limits/cost_sync.use"
    ```

=== "Async"

    ```python hl_lines="7 36 40"
    --8<-- "locks_and_rate_limits/cost_async.py"

    --8<-- "locks_and_rate_limits/cost_async.use"
    ```

## Let calls through while the backend is down

When the backend fails, the call gets through uncounted, and the error goes to `on_error` with
`Operation.RATE_LIMIT`. A broken rate limit shouldn't take your service down.

A call already over the limit is refused all the same, even when the backend fails right after
the count: when pashe can't take back the count of a refused call, or can't start the ban of a
`FixedWindow`. That error goes to `on_error` with `Operation.RATE_LIMIT_REFUSAL`.

When a limit guards against abuse, such as for logins or password resets, you want it to fail
closed. Turn [`fail_open`][pashe.RateLimiter.count(fail_open)] off, and a failing backend raises
[`BackendError`][pashe.errors.BackendError]. `@limiter.limited` takes
[`fail_open`][pashe.RateLimiter.limited(fail_open)] too.

=== "Sync"

    ```python hl_lines="8 39 43 49"
    --8<-- "locks_and_rate_limits/fail_open_sync.py"

    --8<-- "locks_and_rate_limits/fail_open_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 41 45 51"
    --8<-- "locks_and_rate_limits/fail_open_async.py"

    --8<-- "locks_and_rate_limits/fail_open_async.use"
    ```

A call while Redis is down:

=== "fail_open=True, the default"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant limiter as limiter
        participant Redis@{ "type": "database" }
        code->>limiter: search("pot")
        limiter->>Redis: GET
        rect rgba(128, 128, 128, 0.1)
            Note over limiter,Redis: Redis is down
            Redis-->>limiter: fails
        end
        limiter-->>code: through, uncounted
    ```

=== "fail_open=False"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant limiter as limiter
        participant Redis@{ "type": "database" }
        code->>limiter: log_in("ada@example.com")
        limiter->>Redis: GET
        rect rgba(128, 128, 128, 0.1)
            Note over code,Redis: Redis is down, the call is refused
            Redis-->>limiter: fails
            limiter-->>code: BackendError
        end
    ```

## Limit a whole function

[`@limiter.limited`][pashe.RateLimiter.limited] counts every call of a function. Its
[`key`][pashe.RateLimiter.limited(key)] is a template over the arguments, the same as for `@cache`. Without a key, the
function has one counter for all calls.

As in [Basic usage](#basic-usage), it raises before your function runs. It takes `limit`,
`cost` and `fail_open` as `count` does.

## Read what is left

[`limiter.peek(limit, key)`][pashe.RateLimiter.peek] tells what's left of a limit and counts nothing: for the
`RateLimit` headers of a route you don't count, or a page that shows a user their limits. A key over its limit, or
banned, has `remaining` 0.

## Forget a client's calls

[`limiter.reset(limit, key)`][pashe.RateLimiter.reset] forgets every call counted for a key, and a ban of
`FixedWindow` too: unban a user after support checked them, or start a test from zero.

## Set up the limiter

[`backend`][pashe.RateLimiter(backend)] is where the counters live: see [Where it works](#where-it-works). The counters
don't mix with a cache's entries, even over the same backend and `prefix`. The limiter opens and closes as a cache
does, with `async with`, `with`, `open()` and `close()`, and refuses every call with `ClosedError` once closed; closing
it leaves the backend open: it belongs to whoever made it.

[`prefix`][pashe.RateLimiter(prefix)] goes before every key, as the [`prefix`](../cache/index.md#share-one-redis-between-services) of a cache
does. [`hmac_key`][pashe.RateLimiter(hmac_key)] signs the private parts of keys, as the
[`hmac_key`](../cache/index.md#hide-personal-data-in-keys-and-tags) of a cache does. [`hooks`][pashe.RateLimiter(hooks)] hear of the decisions and
the errors: see [Hooks](../hooks/index.md). [`clock`][pashe.RateLimiter(clock)] tells the time. A test gives a clock of
its own: see [Testing](../testing.md#move-the-time-forward).

## Several limits

Each limit has its own counters, named by the key and the limit. Say one address has two limits:
10 calls a minute and 100 an hour. They count separately, and a call passes only when both let it.
If you use the same limit in two places with the same key, they share counters.

## Bursts

A limit is checked in a few calls to the backend, not at once:

1. A sliding window adds the call to its counter, reads the last window, and takes the call back if
   it's over the limit.
2. A fixed window adds the call, then reads or sets the time left.
3. A token bucket reads its moment, then moves it with a compare-and-set, and reads again if another process
   moved it first.

In between, other processes already see the call counted. So under a burst right at the limit, a few
calls may be refused that a single check would let through. Calls over the limit never get through.

## Where it works

In the backend. Over Redis or Postgres that's every process on every machine, over SQLite every process on one machine,
and over memory one process. See [Where each feature works](../../choosing.md#where-each-feature-works).

## HTTP requests

[`RateLimitMiddleware`](../../integrations/rate-limit.md) limits an application or a route, and
[`rate_limit`](../../integrations/frameworks/fastapi.md) a route of FastAPI.

## Choosing a limit

| You have | Use | See |
| --- | --- | --- |
| a limit such as "100 a minute", even across window edges | `SlidingWindow`, such as `SlidingWindow.per_minute(100)` | [`SlidingWindow`](sliding-window.md) |
| a limit that bans for a while once someone goes over it, such as logins | `FixedWindow(..., ban_for=...)` | [`FixedWindow`](fixed-window.md) |
| an even pace with a short burst, such as an API: 10 a second, 50 at once | `TokenBucket`, such as `TokenBucket.per_second(10, burst=50)` | [`TokenBucket`](token-bucket.md) |
| a limit for a whole ASGI application | `RateLimitMiddleware` from `pashe.asgi` | [`RateLimitMiddleware`](../../integrations/rate-limit.md) |
| a limit for a FastAPI route, per current user | `rate_limit` from `pashe.contrib.fastapi` | [FastAPI](../../integrations/frameworks/fastapi.md) |
