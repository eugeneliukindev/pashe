# max_holders

Sometimes a few at once is fine, but not more. [`max_holders`][pashe.Locks.lock(max_holders)] lets that
many hold a lock at the same time, like a semaphore across processes. With `max_holders=3`, a fourth
waits while three hold it.

!!! abstract "API Reference"

    [`max_holders`][pashe.Locks.lock(max_holders)]

Each holder is extended and released on its own.

!!! warning "One number of holders for a key"

    Use the same `max_holders` everywhere you lock a key. Each holder takes one of that many keys in
    the backend, and the first one is the key itself. A lock on the key with fewer holders checks
    fewer of them, and lets in more than either number says.

=== "Sync"

    ```python hl_lines="31 39"
    --8<-- "locks_and_rate_limits/holders_sync.py"


    --8<-- "locks_and_rate_limits/holders_sync.use"
    ```

=== "Async"

    ```python hl_lines="34 42"
    --8<-- "locks_and_rate_limits/holders_async.py"


    --8<-- "locks_and_rate_limits/holders_async.use"
    ```
