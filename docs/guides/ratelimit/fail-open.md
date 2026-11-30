# fail_open

When the backend fails, the call gets through uncounted, and the error goes to `on_error` with
`Operation.RATE_LIMIT`. A broken rate limit shouldn't take your service down.

!!! abstract "API Reference"

    [`fail_open`][pashe.RateLimiter.count(fail_open)]

A call already over the limit is refused all the same, even when the backend fails right after
the count: when pashe can't take back the count of a refused call, or can't start the ban of a
`FixedWindow`. That error goes to `on_error` with `Operation.RATE_LIMIT_REFUSAL`.

## Fail closed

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
