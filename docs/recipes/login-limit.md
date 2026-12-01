# Limit logins

Someone guesses passwords, and you want to stop them after three attempts.

## Count, then ban

The fourth attempt in 15 minutes bans the address for an hour, the right password included:

=== "Sync"

    ```python hl_lines="28 33"
    --8<-- "recipes/login_limit_sync.py"

    --8<-- "recipes/login_limit_sync.use"
    ```

=== "Async"

    ```python hl_lines="32 37"
    --8<-- "recipes/login_limit_async.py"

    --8<-- "recipes/login_limit_async.use"
    ```

## What to watch

`fail_open=False` makes a failing backend refuse the attempt with `BackendError`. By default it would let
everyone through.

See [RateLimiter](../concepts/rate-limiter/index.md).
