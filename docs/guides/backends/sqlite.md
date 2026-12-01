# SQLiteBackend

[`SQLiteBackend`][pashe.backends.SQLiteBackend] keeps entries in an SQLite file. It uses `sqlite3`
from the standard library, so you need no server and no extra.

## Basic usage

=== "Sync"

    ```python
    --8<-- "backends/sqlite_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/sqlite_async.py"
    ```

The entries survive a restart, and every process that opens the file shares them. Think of the
workers on one machine, a CLI from one run to the next, or a desktop app.

## Parameters

- [`path`][pashe.backends.SQLiteBackend(path)]: the file. See [The file](#the-file).
- [`busy_timeout`][pashe.backends.SQLiteBackend(busy_timeout)]: the longest wait for the write of another process. See
  [Several processes](#several-processes).
- [`clock`][pashe.backends.SQLiteBackend(clock)]: the time, for tests.

## The file

Expired entries are never returned, and every write drops them. Keep the file of
[`path`][pashe.backends.SQLiteBackend(path)] on a local disk:
SQLite locks don't work over a network file system. Other machines don't see the file, so for
several machines, use Redis.

## Several processes

Locks, counters and rate limits work across processes, because SQLite writes one at a time. A call
waits up to [`busy_timeout`][pashe.backends.SQLiteBackend(busy_timeout)] for another process's write, 5
seconds by default, then raises `BackendError`.
[`AsyncSQLiteBackend`][pashe.backends.AsyncSQLiteBackend] runs every call in a thread, so that wait
doesn't block any task.
