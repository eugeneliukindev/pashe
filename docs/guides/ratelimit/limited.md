# limited

- API: [`RateLimiter.limited`][pashe.RateLimiter.limited]
  { .pashe-api }

`@limiter.limited` counts every call of a function. Its
[`key`][pashe.RateLimiter.limited(key)] is a template over the arguments, the same as for `@cache`. Without a key, the
function has one counter for all calls.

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
