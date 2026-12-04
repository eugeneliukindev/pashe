# SQLite

[`SQLiteBackend`][pashe.backends.SQLiteBackend] stores entries in an SQLite file. It uses `sqlite3`
from the standard library, so you need no server and no extra.

## Basic usage

=== "Sync"

    ```python hl_lines="4-5 7"
    --8<-- "backends/sqlite_sync.py"
    ```

=== "Async"

    ```python hl_lines="4-5 7"
    --8<-- "backends/sqlite_async.py"
    ```

The entries survive a restart, and every process that opens the file shares them. Think of the
workers on one machine, a CLI from one run to the next, or a desktop app.

## Choose the file

[`path`][pashe.backends.SQLiteBackend(path)] is the file. Expired entries are never returned, and every write deletes
some of them. Other machines don't see the file: for several machines, [choose another
backend](index.md#choosing-a-backend).

!!! warning "Keep the file on a local disk"

    SQLite locks don't work over a network file system, so two processes that write at once may corrupt the file.

## Wait for other processes

Locks, counters and rate limits work across processes, because SQLite writes one at a time. A call
waits up to [`timeout`][pashe.backends.SQLiteBackend(timeout)] for another process's write, 5
seconds by default, then raises `BackendError`.
[`AsyncSQLiteBackend`][pashe.backends.AsyncSQLiteBackend] runs every call in a thread, so that wait
doesn't block any task.

## Bound the file

[`max_entries`][pashe.backends.SQLiteBackend(max_entries)] bounds the file: past it, a write evicts the entry that
would expire first, and an entry with no TTL last. Locks and the counts of rate limits stay. Without it, the file keeps
every live entry, and grows with them.

## Set the time in tests

[`clock`][pashe.backends.SQLiteBackend(clock)]: it tells the time. A test gives a clock of its own: see
[Testing](../testing.md#move-the-time-forward).
