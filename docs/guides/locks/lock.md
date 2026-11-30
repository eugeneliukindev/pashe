# lock

Say only one process at a time should build a report. Wrap that block in
[`locks.lock`][pashe.Locks.lock]: it gives you a [`Lock`][pashe.locks.Lock], held for
[`ttl`][pashe.Locks.lock(ttl)].

!!! abstract "API Reference"

    [`Locks.lock`][pashe.Locks.lock]

1. The first process takes the lock for 30 seconds, and runs the block.
2. Another process waits at its `with`.
3. Every 10 seconds the lock is extended to 30 again, while the block runs.
4. The block ends, the lock is released, and the other process takes it.

=== "Sync"

    ```python hl_lines="32"
    --8<-- "locks_and_rate_limits/lock_sync.py"


    --8<-- "locks_and_rate_limits/lock_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "locks_and_rate_limits/lock_async.py"


    --8<-- "locks_and_rate_limits/lock_async.use"
    ```

## `ttl`

The lock is extended every third of its [`ttl`][pashe.Locks.lock(ttl)] while the block runs, so the
block can run longer than
`ttl`. The `ttl` only matters when a process dies: then its lock frees
itself.

## `LockLostError`

The lock can expire while the block runs, for example when Redis was unreachable for longer
than `ttl`. Then someone else may hold it now, and you get
[`LockLostError`][pashe.errors.LockLostError]. A sync block runs to its end first, since a
thread can't be interrupted. An async block is cancelled right away.

## `timeout`

By default, entering a lock waits as long as someone else holds it, with no limit. Set
[`timeout`][pashe.Locks.lock(timeout)] to cap the wait: when it runs out, you get
[`LockTimeoutError`][pashe.errors.LockTimeoutError].

=== "Sync"

    ```python hl_lines="34"
    --8<-- "locks_and_rate_limits/timeout_sync.py"


    --8<-- "locks_and_rate_limits/timeout_sync.use"
    ```

=== "Async"

    ```python hl_lines="37"
    --8<-- "locks_and_rate_limits/timeout_async.py"


    --8<-- "locks_and_rate_limits/timeout_async.use"
    ```
