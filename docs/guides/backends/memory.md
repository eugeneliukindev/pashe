# MemoryBackend

[`MemoryBackend`][pashe.backends.MemoryBackend] keeps entries in the process's own memory.

=== "Sync"

    ```python
    --8<-- "backends/memory_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/memory_async.py"
    ```

## How it works

### Scope

Other processes don't see its entries. Use it for tests, for a single process, as a fallback, and
as the local side of a near cache.

### Eviction

Past `max_entries` or `max_bytes`, it evicts by [SIEVE](https://cachemon.github.io/SIEVE-website/): a hit
only marks an entry as read, and a hand that walks from the oldest spares a read entry once and
evicts the first unread one. An entry read once and never again goes soon, and a hot one stays, with
fewer misses than LRU on most loads. A live lock or counter goes only when nothing else is left.

### Large values

A single value bigger than `max_bytes` isn't stored: it raises `ValueTooLargeError`. A cached
function still answers with it and reports the error to `on_error`.

## Parameters

### `max_entries`

[`max_entries`][pashe.backends.MemoryBackend(max_entries)] caps how many entries it holds: 1000 by default.

### `max_bytes`

[`max_bytes`][pashe.backends.MemoryBackend(max_bytes)] caps how many bytes they take. By default they may be of any
size, so set it when results are large.
