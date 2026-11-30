# try_lock

If another process is already building the report, there's no need to wait for it.
[`try_lock`][pashe.Locks.try_lock] takes the lock only if it's free right now, and gives you
`None` when someone holds it.

!!! abstract "API Reference"

    [`Locks.try_lock`][pashe.Locks.try_lock]

It never waits, so it doesn't take a `timeout`.

=== "Sync"

    ```python hl_lines="32"
    --8<-- "locks_and_rate_limits/try_lock_sync.py"


    --8<-- "locks_and_rate_limits/try_lock_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "locks_and_rate_limits/try_lock_async.py"


    --8<-- "locks_and_rate_limits/try_lock_async.use"
    ```
