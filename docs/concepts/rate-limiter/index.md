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

        ```python hl_lines="4-6 28 31"
        --8<-- "locks_and_rate_limits/limited_sync.py"

        --8<-- "locks_and_rate_limits/limited_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-8 31 34"
        --8<-- "locks_and_rate_limits/limited_async.py"

        --8<-- "locks_and_rate_limits/limited_async.use"
        ```

## Count a call

[`limiter.count`][pashe.RateLimiter.count] counts one call for a key you choose, such as a client's address.

=== "Sync"

    ```python hl_lines="6-8 32 35 42"
    --8<-- "locks_and_rate_limits/rate_limit_sync.py"

    --8<-- "locks_and_rate_limits/rate_limit_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 34-36 39 46"
    --8<-- "locks_and_rate_limits/rate_limit_async.py"

    --8<-- "locks_and_rate_limits/rate_limit_async.use"
    ```

!!! tip "Tell the client when to come back"

    A call over the limit raises `RateLimitedError`. Put its `retry_after_seconds` in a `Retry-After` header.

The limit is a [`SlidingWindow`](sliding-window.md), a [`FixedWindow`](fixed-window.md), which bans a client over it,
or a [`TokenBucket`](token-bucket.md), which keeps a pace and allows a burst. The [`key`][pashe.RateLimiter.count(key)]
says who is limited, such as an address.

`count` returns a [`RateLimitState`][pashe.limits.RateLimitState], what is left of the limit.

!!! note "`None` means the call went uncounted"

    When the backend failed, `count` returns `None`, and the call gets through: see
    [Let calls through while the backend is down](#let-calls-through-while-the-backend-is-down).

## Cost more for a heavy call

Some calls cost your source more than others, such as an exact search. Give such a call a
[`cost`][pashe.RateLimiter.count(cost)], and it counts as that many calls.
When every call of a function is heavy, give the [`cost`][pashe.RateLimiter.limited(cost)] to
`@limiter.limited`.

=== "Sync"

    ```python hl_lines="6-8 30 32 36"
    --8<-- "locks_and_rate_limits/cost_sync.py"

    --8<-- "locks_and_rate_limits/cost_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32-34 36 40"
    --8<-- "locks_and_rate_limits/cost_async.py"

    --8<-- "locks_and_rate_limits/cost_async.use"
    ```

## Let calls through while the backend is down

When the backend fails, the call gets through uncounted, and the error goes to `on_error` with
`Operation.RATE_LIMIT`. A broken rate limit shouldn't take your service down.

??? info "A call already over the limit stays refused"

    The backend can fail right after the count: pashe can't take back the count of a refused call, or can't start the
    ban of a `FixedWindow`. The call is refused all the same, and that error goes to `on_error` with
    `Operation.RATE_LIMIT_REFUSAL`.

!!! warning "Fail closed where a limit guards against abuse"

    A limit on logins or password resets that lets calls through while Redis is down lets a password guesser through
    too. Turn [`fail_open`][pashe.RateLimiter.count(fail_open)] off, and a failing backend raises
    [`BackendError`][pashe.errors.BackendError]. `@limiter.limited` takes
    [`fail_open`][pashe.RateLimiter.limited(fail_open)] too.

=== "Sync"

    ```python hl_lines="8-10 37 39 43 49"
    --8<-- "locks_and_rate_limits/fail_open_sync.py"

    --8<-- "locks_and_rate_limits/fail_open_sync.use"
    ```

=== "Async"

    ```python hl_lines="9-11 39 41 45 51"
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
don't mix with a cache's entries, even over the same backend and `prefix`. The limiter
[opens and closes as a cache does](../../getting-started.md#open-and-close-it).

[`prefix`][pashe.RateLimiter(prefix)] goes before every key, as the
[`prefix`](../cache/index.md#share-one-redis-between-services) of a cache does.
[`hmac_key`][pashe.RateLimiter(hmac_key)] signs the private parts of keys, as the
[`hmac_key`](../cache/index.md#hide-personal-data-in-keys-and-tags) of a cache does.
[`hooks`][pashe.RateLimiter(hooks)] hear of the decisions and the errors: see [Hooks](../hooks/index.md).
[`clock`][pashe.RateLimiter(clock)] tells the time. A test gives a clock of
its own: see [Testing](../testing.md#move-the-time-forward).

## Several limits

Each limit has its own counters, named by the key and the limit. Say one address has two limits:
10 calls a minute and 100 an hour. They count separately, and a call passes only when both let it.

!!! warning "The same limit and key share counters"

    Use the same limit in two places with the same key, and a call in one counts against the other.

## Bursts

Under a burst right at the limit, a few calls may be refused that a single check would let through. Calls over the
limit never get through.

??? info "Why a burst can refuse a call under the limit"

    A limit is checked in a few calls to the backend, not at once:

    1. A sliding window adds the call to its counter, reads the last window, and takes the call back if
       it's over the limit.
    2. A fixed window adds the call, then reads or sets the time left.
    3. A token bucket reads its moment, then moves it with a compare-and-set, and reads again if another process
       moved it first.

    In between, other processes already see the call counted.

## Where it works

A limit counts across every process that shares its backend: see
[Where each feature works](../../concepts.md#where-each-feature-works).

## HTTP requests

[`RateLimitMiddleware`](../../integrations/rate-limit.md) limits an application or a route, and
[`rate_limit`](../../integrations/frameworks/fastapi.md) a route of FastAPI.

## Choosing a limit

- A limit such as "100 a minute", even across window edges: [`SlidingWindow`](sliding-window.md), such as
  `SlidingWindow.per_minute(100)`.
- A limit that bans for a while once someone goes over it, such as logins: [`FixedWindow`](fixed-window.md), such as
  `FixedWindow(..., ban_for=...)`.
- An even pace with a short burst, such as an API at 10 a second and 50 at once: [`TokenBucket`](token-bucket.md),
  such as `TokenBucket.per_second(10, burst=50)`.
- A limit for a whole ASGI application: [`RateLimitMiddleware`](../../integrations/rate-limit.md) from `pashe.asgi`.
- A limit for a FastAPI route, per current user: [`rate_limit`](../../integrations/frameworks/fastapi.md) from
  `pashe.contrib.fastapi`.
