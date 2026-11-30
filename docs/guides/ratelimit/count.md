# count

[`limiter.count`][pashe.RateLimiter.count] counts one call for a key you choose, such as a client's address.

!!! abstract "API Reference"

    [`RateLimiter.count`][pashe.RateLimiter.count] -
    [`RateLimitState`][pashe.ratelimit.RateLimitState]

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

## `RateLimitState`

`count` returns a [`RateLimitState`][pashe.ratelimit.RateLimitState], what is left of the limit.
It's `None` when the backend failed, and the call got through uncounted.
