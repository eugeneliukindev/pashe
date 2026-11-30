# cost

Some calls cost your source more than others, such as an exact search. Give such a call a
[`cost`][pashe.RateLimiter.count(cost)], and it counts as that many calls.
When every call of a function is heavy, give the [`cost`][pashe.RateLimiter.limited(cost)] to
`@limiter.limited`.

!!! abstract "API Reference"

    [`cost`][pashe.RateLimiter.count(cost)]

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
