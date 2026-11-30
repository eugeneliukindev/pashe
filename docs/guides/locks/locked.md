# locked

[`@locks.locked`][pashe.Locks.locked] runs every call of a function under a lock, as if you put
`with locks.lock(...)` around it. Its [`key`][pashe.Locks.locked(key)] is a template over the
arguments, the same as for `@cache`. Without a key, all calls of the function share one lock.

!!! abstract "API Reference"

    [`Locks.locked`][pashe.Locks.locked]

=== "Sync"

    ```python hl_lines="31"
    --8<-- "locks_and_rate_limits/locked_sync.py"


    --8<-- "locks_and_rate_limits/locked_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "locks_and_rate_limits/locked_async.py"


    --8<-- "locks_and_rate_limits/locked_async.use"
    ```

## Cached functions

With `@locks.locked`, each waiter runs the function itself once the lock is free. Do you want
one load for the whole service, with the waiters getting its result? Then give the cached
function `stampede=Stampede(lock_for=...)` instead: see
[`lock_for`](../options/stampede/lock-for.md).
