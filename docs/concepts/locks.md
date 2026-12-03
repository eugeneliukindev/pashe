# Locks

Two processes that run the same work at once, such as a report, do it twice, and may clash.
[`Locks`][pashe.Locks] runs work in one process at a time, however many processes you run.

## Basic usage

A lock lives in a backend. Make the locks over the one every process shares:

=== "Sync"

    ```python
    from pashe import Locks
    from pashe.backends import SQLiteBackend

    locks = Locks(SQLiteBackend("cache.db"))  # every process of this machine
    ```

=== "Async"

    ```python
    from pashe import AsyncLocks
    from pashe.backends import AsyncSQLiteBackend

    locks = AsyncLocks(AsyncSQLiteBackend("cache.db"))  # every process of this machine
    ```

Put the work under a lock, and give the lock a name:

=== "Sync"

    ```python
    def build_report() -> str:
        with locks.lock("report", ttl=30):
            row = fetch_one("SELECT sum(total) AS total FROM orders")
        return f"sold for {row['total']}"
    ```

=== "Async"

    ```python
    async def build_report() -> str:
        async with locks.lock("report", ttl=30):
            row = await fetch_one("SELECT sum(total) AS total FROM orders")
        return f"sold for {row['total']}"
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="5 28 32"
        --8<-- "locks_and_rate_limits/lock_sync.py"

        --8<-- "locks_and_rate_limits/lock_sync.use"
        ```

    === "Async"

        ```python hl_lines="7 31 35"
        --8<-- "locks_and_rate_limits/lock_async.py"

        --8<-- "locks_and_rate_limits/lock_async.use"
        ```

## How it works

Now two processes call it at the same time. The first takes the lock and builds the report. The second waits at its
`with`, and goes on once the block of the first ends:

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    box rgba(128, 128, 128, 0.1) process 1
        participant p1 as process 1
    end
    box rgba(128, 128, 128, 0.1) process 2
        participant p2 as process 2
    end
    participant lock@{ "type": "database" }
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 holds the lock
        p1->>lock: lock("report")
        Note over p1: builds
        p2->>lock: 1 s, lock("report")
        Note over p2: waits
        p1->>lock: 10 s, releases
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 2 holds the lock
        Note over p2: builds
        p2->>lock: 20 s, releases
    end
```

[`lock`][pashe.Locks.lock] gives a [`Lock`][pashe.locks.Lock] for a `with` block: entering it takes the lock, leaving it
releases it, as in [Basic usage](#basic-usage). Its [`key`][pashe.Locks.lock(key)] names the lock.

## Free the lock of a dead process

While the block runs, its lock is extended to `ttl` again, every third of it. So the block can run longer than `ttl`.
When a process dies, nobody extends its lock, and it frees itself within `ttl`.

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    box rgba(128, 128, 128, 0.1) process 1
        participant p1 as process 1
    end
    box rgba(128, 128, 128, 0.1) process 2
        participant p2 as process 2
    end
    participant lock@{ "type": "database" }
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 holds the lock
        par
            p1->>lock: lock("report", ttl=30)
        and
            p2->>lock: lock("report")
        end
        Note over p2: waits
        p1->>lock: 10 s, extends to 40 s
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 is gone, the lock waits out its ttl
        Note over p1: 15 s, dies
        Note over p1,lock: 40 s, ttl=30 ends
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 2 holds the lock
        Note over p2: builds
    end
```

## Wait for a lock

By default, entering a lock waits as long as someone else holds it, with no limit. Set `timeout` to cap the wait: when
it runs out, you get [`LockTimeoutError`][pashe.errors.LockTimeoutError].

=== "Sync"

    ```python hl_lines="5 29 34"
    --8<-- "locks_and_rate_limits/timeout_sync.py"

    --8<-- "locks_and_rate_limits/timeout_sync.use"
    ```

=== "Async"

    ```python hl_lines="7 37"
    --8<-- "locks_and_rate_limits/timeout_async.py"

    --8<-- "locks_and_rate_limits/timeout_async.use"
    ```

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    box rgba(128, 128, 128, 0.1) process 1
        participant p1 as process 1
    end
    box rgba(128, 128, 128, 0.1) process 2
        participant p2 as process 2
    end
    participant lock@{ "type": "database" }
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 holds the lock
        p1->>lock: lock
        p2->>lock: 1 s, lock
        Note over p2: waits
        rect rgba(128, 128, 128, 0.1)
            Note over p1,lock: 6 s, timeout=5 ends
            lock-->>p2: LockTimeoutError
        end
        p1->>lock: 10 s, releases
    end
```

## Let a few hold it at once

Sometimes a few at once is fine, but not more. With `max_holders=3` a lock is a semaphore across processes: a fourth
waits while three hold it. Each holder is extended and released on its own.

=== "Sync"

    ```python hl_lines="5 28 31 39"
    --8<-- "locks_and_rate_limits/holders_sync.py"

    --8<-- "locks_and_rate_limits/holders_sync.use"
    ```

=== "Async"

    ```python hl_lines="7 34 42"
    --8<-- "locks_and_rate_limits/holders_async.py"

    --8<-- "locks_and_rate_limits/holders_async.use"
    ```

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    box rgba(128, 128, 128, 0.1) process 1
        participant p1 as process 1
    end
    box rgba(128, 128, 128, 0.1) process 2
        participant p2 as process 2
    end
    box rgba(128, 128, 128, 0.1) process 3
        participant p3 as process 3
    end
    participant lock@{ "type": "database" }
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: processes 1 and 2 hold the lock, max_holders=2
        par
            p1->>lock: export("done")
        and
            p2->>lock: export("done")
        and
            p3->>lock: export("done")
        end
        Note over p3: waits
        p1->>lock: 10 s, releases
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: processes 2 and 3 hold the lock
        Note over p3: exports
        p2->>lock: releases
        p3->>lock: 20 s, releases
    end
```

!!! warning "One number of holders for a key"

    Use the same `max_holders` everywhere you lock a key. Each holder takes one of that many keys in
    the backend, and the first one is the key itself. A lock on the key with fewer holders checks
    fewer of them, and lets in more than either number says.

## Skip work another process runs

Is another process already building the report? Then there may be no need to wait for it. `try_lock` takes the lock
only if it's free right now, and gives you `None` when someone holds it. It never waits, so it takes no `timeout`.

=== "Sync"

    ```python hl_lines="5 28 32"
    --8<-- "locks_and_rate_limits/try_lock_sync.py"

    --8<-- "locks_and_rate_limits/try_lock_sync.use"
    ```

=== "Async"

    ```python hl_lines="7 35"
    --8<-- "locks_and_rate_limits/try_lock_async.py"

    --8<-- "locks_and_rate_limits/try_lock_async.use"
    ```

Process 2 asks for a lock that process 1 holds:

=== "lock"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        box rgba(128, 128, 128, 0.1) process 1
            participant p1 as process 1
        end
        box rgba(128, 128, 128, 0.1) process 2
            participant p2 as process 2
        end
        participant lock@{ "type": "database" }
        rect rgba(128, 128, 128, 0.1)
            Note over p1,lock: process 1 holds the lock
            p1->>lock: lock
            p2->>lock: 1 s, lock
            Note over p2: waits
            p1->>lock: 10 s, releases
        end
        rect rgba(128, 128, 128, 0.1)
            Note over p1,lock: process 2 holds the lock
            Note over p2: builds
        end
    ```

=== "try_lock"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        box rgba(128, 128, 128, 0.1) process 1
            participant p1 as process 1
        end
        box rgba(128, 128, 128, 0.1) process 2
            participant p2 as process 2
        end
        participant lock@{ "type": "database" }
        rect rgba(128, 128, 128, 0.1)
            Note over p1,lock: process 1 holds the lock
            p1->>lock: try_lock
            p2->>lock: 1 s, try_lock
            rect rgba(128, 128, 128, 0.1)
                Note over p2,lock: refused at once
                lock-->>p2: None
            end
            p1->>lock: 10 s, releases
        end
        Note over p2: has gone on
    ```

## Lock a whole function

`@locks.locked` runs every call of a function under a lock, as if you put `with locks.lock(...)` around it. Its
[`key`][pashe.Locks.locked(key)] is a template over the arguments, the same as for `@cache`. Without a key, all calls
of the function share one lock. It takes `ttl`, `timeout` and `max_holders` as `lock` does.

=== "Sync"

    ```python hl_lines="5 28 31"
    --8<-- "locks_and_rate_limits/locked_sync.py"

    --8<-- "locks_and_rate_limits/locked_sync.use"
    ```

=== "Async"

    ```python hl_lines="7 34"
    --8<-- "locks_and_rate_limits/locked_async.py"

    --8<-- "locks_and_rate_limits/locked_async.use"
    ```

!!! tip "A cached function has a lock of its own"

    Here each waiter runs the function itself once the lock is free. Want one load for the whole service, with the
    waiters getting its result? Give the cached function `Stampede(lock_ttl=...)`: see
    [`lock_ttl`](cache/options/stampede.md#share-one-load-across-processes).

## Set up the locks

[`backend`][pashe.Locks(backend)] is where the locks live: see [Where it works](#where-it-works). The locks don't mix
with the entries of a cache, even over the same backend and `prefix`. They open and close as a cache does, with
`async with`, `with`, `open()` and `close()`, and refuse every call with `ClosedError` once closed; closing them leaves
the backend open: it belongs to whoever made it.

[`prefix`][pashe.Locks(prefix)] goes before every key, as the [`prefix`](cache/index.md#share-one-redis-between-services) of a cache does.
[`hmac_key`][pashe.Locks(hmac_key)] signs the private parts of keys, as the [`hmac_key`](cache/index.md#hide-personal-data-in-keys-and-tags) of a
cache does. [`hooks`][pashe.Locks(hooks)] hear of the errors of the backend: see [Hooks](hooks/index.md).

## Lost locks

A lock can end while its block runs, for example when Redis was unreachable for longer than `ttl`. Then someone else
may hold it now, and you get [`LockLostError`][pashe.errors.LockLostError]. A sync block runs to its end first, since a
thread can't be interrupted. An async block is cancelled right away.

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    box rgba(128, 128, 128, 0.1) process 1
        participant p1 as process 1
    end
    box rgba(128, 128, 128, 0.1) process 2
        participant p2 as process 2
    end
    participant lock@{ "type": "database" }
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 holds the lock
        p1->>lock: lock("report", ttl=30)
        Note over p1: builds
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 cannot reach Redis, the lock waits out its ttl
        Note over p1: 5 s, loses Redis
        Note over p1,lock: 30 s, ttl=30 ends
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 2 holds the lock
        p2->>lock: 31 s, lock("report")
        Note over p2: builds
    end
    rect rgba(128, 128, 128, 0.1)
        Note over p1,lock: process 1 learns it lost the lock
        lock-->>p1: 40 s, LockLostError
    end
```

## Refuse a late write

`LockLostError` comes after the fact. A process can also stop for longer than `ttl` with no error at all, such as in a
pause of the garbage collector, and then write as if it still held the lock, over the work of the next holder. No check
before the write helps: the pause can come between the check and the write.

[`fence`][pashe.locks.Lock.fence] gives each hold of a lock a number greater than the number of every holder before.
Write it next to the data, and have the write change nothing when the stored number is greater: the late holder writes
with an older number, so its write is refused.

=== "Sync"

    ```python hl_lines="37 39 42"
    --8<-- "locks_and_rate_limits/fence_sync.py"

    --8<-- "locks_and_rate_limits/fence_sync.use"
    ```

=== "Async"

    ```python hl_lines="42 44 47"
    --8<-- "locks_and_rate_limits/fence_async.py"

    --8<-- "locks_and_rate_limits/fence_async.use"
    ```

The first call within a hold asks the backend, and later calls return the same number. A fence protects only where the
storage compares it, as the `WHERE` above does: an API that ignores the number gets the late write all the same.

!!! note "A counter the backend evicted"

    The numbers come from a counter in the backend with no `ttl`. If the backend evicts it, as Redis with
    `allkeys-lru` or memcached can, the next counter starts from the clock in microseconds, which is past every number
    the old one gave.

## Where it works

In the backend. Over Redis or Postgres that's every process on every machine, over SQLite every process on one machine,
and over memory one process. See [Where each feature works](../choosing.md#where-each-feature-works).

## Choosing a lock

| You have | Use | See |
| --- | --- | --- |
| a block that only one process at a time may run | `with locks.lock(...)` | [Basic usage](#basic-usage) |
| a job that should skip when another process is already running it | `locks.try_lock(...)` | [`try_lock`](#skip-work-another-process-runs) |
| a function that one process at a time may run, where each call does its own work | `@locks.locked(...)` | [`locked`](#lock-a-whole-function) |
| a function that a few may run at once, such as three exports | `@locks.locked(..., max_holders=3)` | [`max_holders`](#let-a-few-hold-it-at-once) |
| a write that a holder who lost the lock must not make, such as after a long pause | `lock.fence()` | [`fence`](#refuse-a-late-write) |
| a cached function whose load only one process should run, while the others take its result | `Stampede(lock_ttl=...)` | [`lock_ttl`](cache/options/stampede.md#share-one-load-across-processes) |
