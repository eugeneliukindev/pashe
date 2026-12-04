# Limit logins

Someone guesses passwords, and you want to stop them after three attempts.

## Count, then ban

The fourth attempt in 15 minutes bans the address for an hour, the right password included:

=== "Sync"

    ```python hl_lines="6-9 26 28 33"
    --8<-- "recipes/login_limit_sync.py"

    --8<-- "recipes/login_limit_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-10 28-30 32 37"
    --8<-- "recipes/login_limit_async.py"

    --8<-- "recipes/login_limit_async.use"
    ```

!!! warning "By default a failing backend lets everyone through"

    `fail_open=False` makes it refuse the attempt with `BackendError` instead.

See [RateLimiter](../concepts/rate-limiter/index.md).
