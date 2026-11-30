# Locks

Some work must run in one process at a time, even when you run many. [`Locks`][pashe.Locks],
from `pashe`, takes locks that live in a backend, so every process that uses it shares them: one
holder at a time, in any process. [`AsyncLocks`][pashe.AsyncLocks] is the async side.

!!! abstract "API Reference"

    [`Locks`][pashe.Locks] -
    [`Lock`][pashe.locks.Lock]

Locks don't mix with a cache's entries, even over the same backend and `prefix`. They don't close
anything either: the backend belongs to whoever created it.

!!! info "Where it works"

    In the backend. Over Redis that's every process on every machine, over SQLite every process
    on one machine, and over memory one process. See
    [Where each feature works](../operations/choosing.md#where-each-feature-works).

## Which lock to take

| You have | Take | See |
| --- | --- | --- |
| a block that only one process at a time may run | `with locks.lock(...)` | [`lock`](lock.md) |
| a job that should skip when another process is already running it | `locks.try_lock(...)` | [`try_lock`](try-lock.md) |
| a function that one process at a time may run, where each call does its own work | `@locks.locked(...)` | [`locked`](locked.md) |
| a function that a few may run at once, such as three exports | `@locks.locked(..., max_holders=3)` | [`max_holders`](max-holders.md) |
| a cached function whose load only one process should run, while the others take its result | `Stampede(lock_for=...)`, not `@locks.locked` | [`lock_for`](../options/stampede/lock-for.md) |
