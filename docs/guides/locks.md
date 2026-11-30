# Locks

Some work must run in one process at a time, even when you run many. [`Locks`][pashe.Locks],
from `pashe`, takes locks that live in a backend, so every process that uses it shares them: one
holder at a time, in any process. [`AsyncLocks`][pashe.AsyncLocks] is the async side.

Locks don't mix with a cache's entries, even over the same backend and `prefix`. They don't close
anything either: the backend belongs to whoever created it.

!!! info "Where it works"

    In the backend. Over Redis that's every process on every machine, over SQLite every process
    on one machine, and over memory one process. See
    [Where each feature works](operations/choosing.md#where-each-feature-works).

## Which lock to take

| You have | Take | See |
| --- | --- | --- |
| a block that only one process at a time may run | `with locks.lock(...)` | [`lock`](#lock) |
| a job that should skip when another process is already running it | `locks.try_lock(...)` | [`try_lock`](#try_lock) |
| a function that one process at a time may run, where each call does its own work | `@locks.locked(...)` | [`locked`](#locked) |
| a function that a few may run at once, such as three exports | `@locks.locked(..., max_holders=3)` | [`max_holders`](#max_holders) |
| a cached function whose load only one process should run, while the others take its result | `Stampede(lock_for=...)`, not `@locks.locked` | [`lock_for`](options/stampede.md#lock_for) |

The same report, and two processes that build it at once. They differ in what the second one does:

=== "lock"

    It waits, then builds the report too.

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

=== "lock with a timeout"

    It waits for a while, then gives up.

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

=== "try_lock"

    It doesn't wait.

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

=== "locked"

    As `lock`, for every call of a function.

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

=== "max_holders"

    Two may build at once, so it builds too.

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

## `lock`

Say only one process at a time should build a report. Wrap that block in
[`locks.lock`][pashe.Locks.lock]: it gives you a [`Lock`][pashe.locks.Lock], held for
[`ttl`][pashe.Locks.lock(ttl)].

1. The first process takes the lock for 30 seconds, and runs the block.
2. Another process waits at its `with`.
3. Every 10 seconds the lock is extended to 30 again, while the block runs.
4. The block ends, the lock is released, and the other process takes it.

### `ttl`

The lock is extended every third of its [`ttl`][pashe.Locks.lock(ttl)] while the block runs, so the
block can run longer than
`ttl`. The `ttl` only matters when a process dies: then its lock frees
itself.

### `LockLostError`

The lock can expire while the block runs, for example when Redis was unreachable for longer
than `ttl`. Then someone else may hold it now, and you get
[`LockLostError`][pashe.errors.LockLostError]. A sync block runs to its end first, since a
thread can't be interrupted. An async block is cancelled right away.

### `timeout`

By default, entering a lock waits as long as someone else holds it, with no limit. Set
[`timeout`][pashe.Locks.lock(timeout)] to cap the wait: when it runs out, you get
[`LockTimeoutError`][pashe.errors.LockTimeoutError].

## `locked`

[`@locks.locked`][pashe.Locks.locked] runs every call of a function under a lock, as if you put
`with locks.lock(...)` around it. Its [`key`][pashe.Locks.locked(key)] is a template over the
arguments, the same as for `@cache`. Without a key, all calls of the function share one lock.

### Cached functions

With `@locks.locked`, each waiter runs the function itself once the lock is free. Do you want
one load for the whole service, with the waiters getting its result? Then give the cached
function `stampede=Stampede(lock_for=...)` instead: see
[`lock_for`](options/stampede.md#lock_for).

## `try_lock`

If another process is already building the report, there's no need to wait for it.
[`try_lock`][pashe.Locks.try_lock] takes the lock only if it's free right now, and gives you
`None` when someone holds it.

It never waits, so it doesn't take a `timeout`.

## `max_holders`

Sometimes a few at once is fine, but not more. [`max_holders`][pashe.Locks.lock(max_holders)] lets that
many hold a lock at the same time, like a semaphore across processes. With `max_holders=3`, a fourth
waits while three hold it.

Each holder is extended and released on its own.

!!! warning "One number of holders for a key"

    Use the same `max_holders` everywhere you lock a key. Each holder takes one of that many keys in
    the backend, and the first one is the key itself. A lock on the key with fewer holders checks
    fewer of them, and lets in more than either number says.

## `Lock`

`lock` and `try_lock` give you a [`Lock`][pashe.locks.Lock]: an object for a `with` block, or `async with` for
[`AsyncLock`][pashe.locks.AsyncLock]. Entering the block takes the lock, unless `try_lock` already has.
Leaving it releases it.

## Parameters of `Locks`

| Parameter | What it is |
| --- | --- |
| [`backend`][pashe.Locks(backend)] | where the locks live, so which processes share them |
| [`prefix`][pashe.Locks(prefix)] | goes before every lock, as a cache puts its own before its keys |
| [`hooks`][pashe.Locks(hooks)] | hear of a release that failed |
| [`key_secret`][pashe.Locks(key_secret)] | the secret of `{name:hmac}` in the keys of `locked` |

## Every option

=== "Sync"

    ```python
    --8<-- "locks_and_rate_limits/lock_options_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "locks_and_rate_limits/lock_options_async.py"
    ```
