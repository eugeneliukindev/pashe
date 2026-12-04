# Memory

[`MemoryBackend`][pashe.backends.MemoryBackend] stores entries in the process's own memory. Other processes don't see
its entries. Use it for tests, for a single process, as a fallback, and as the local side of a near cache.

## Basic usage

Make it with its limits:

=== "Sync"

    ```python hl_lines="1 3"
    --8<-- "backends/memory_sync.py"
    ```

=== "Async"

    ```python hl_lines="1 3"
    --8<-- "backends/memory_async.py"
    ```

## Bound the memory

Past [`max_entries`][pashe.backends.MemoryBackend(max_entries)], 1000 by default, or `max_bytes`, it evicts the entry
least likely to be read again. A live lock or counter goes only when nothing else is left.

!!! tip "Set `max_bytes` when results are large"

    1000 entries may be of any size, so a few large results can fill the memory of the process.

??? info "How SIEVE picks the entry to evict"

    It evicts by [SIEVE](https://cachemon.github.io/SIEVE-website/): a hit only marks an entry as read, and a hand that
    walks from the oldest spares a read entry once and evicts the first unread one. An entry read once and never again
    goes soon, and a hot one stays, with fewer misses than LRU on most loads.

### A value too large

A single value bigger than [`max_bytes`][pashe.backends.MemoryBackend(max_bytes)] isn't stored: it raises
`EntryTooLargeError`. A cached function still answers with it and reports the error to `on_error`.

## Set the time in tests

[`clock`][pashe.backends.MemoryBackend(clock)]: it tells the time. A test gives a clock of its own: see
[Testing](../testing.md#move-the-time-forward).
