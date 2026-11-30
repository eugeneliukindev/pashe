# MemoryBackend

[`MemoryBackend`][pashe.backends.MemoryBackend] keeps entries in the process's own memory.

!!! abstract "API Reference"

    [`MemoryBackend`][pashe.backends.MemoryBackend]

=== "Sync"

    ```python
    --8<-- "backends/memory_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/memory_async.py"
    ```

## Scope

Other processes don't see its entries. Use it for tests, for a single process, as a fallback, and
as the local side of a near cache.

## `max_entries` and `max_bytes`

You can cap its size with [`max_entries`][pashe.backends.MemoryBackend(max_entries)] and
[`max_bytes`][pashe.backends.MemoryBackend(max_bytes)]. By default it holds
1000 entries, of any size.

### Eviction

When it goes past either one, it evicts by [SIEVE](https://cachemon.github.io/SIEVE-website/): a hit
only marks an entry as read, and a hand that walks from the oldest spares a read entry once and
evicts the first unread one. An entry read once and never again goes soon, and a hot one stays, with
fewer misses than LRU on most loads. A live lock or counter goes only when nothing else is left.

### Large values

A single value bigger than `max_bytes` isn't stored: it raises `ValueTooLargeError`. A cached
function still answers with it and reports the error to `on_error`.
