# Backend

```python
from pashe.backends import AsyncBackend, AsyncScanningBackend, Backend, ScanningBackend
```

[`Backend`][pashe.backends.Backend] is the base class of a backend of your own.
Yours may take any store that holds bytes.

Subclass [`Backend`][pashe.backends.Backend], or [`AsyncBackend`][pashe.backends.AsyncBackend], and
implement its abstract methods.
`get` and `set` go through the batch methods, and `delete_many` through `delete`, unless you write
faster ones.

The cache passes arguments by position, and `ttl` by name to `set`, `set_many`, `add` and `incr`, so
you can name the other parameters as you like.

## Basic usage

This one stores entries in a `dict`. No other call gets in the middle of a method: the sync one holds a lock, and the
async one awaits nothing.

=== "Sync"

    ```python hl_lines="35 120"
    --8<-- "backends/custom_sync.py"

    --8<-- "backends/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="37 112"
    --8<-- "backends/custom_async.py"

    --8<-- "backends/custom_async.use"
    ```

## What needs each method

Some part of a cache uses every method:

- entries need the reads and writes;
- tags need `add`, `set_many` and `expire`;
- locks, and the load lock of [`Stampede.lock_ttl`](../cache/options/stampede.md#lock_ttl), need
  `add`, `delete_if_equals` and `expire_if_equals`;
- rate limits need `incr`, `expire` and `ttl`.

## `delete_starting_with`

Can your store find its keys by how they start? Subclass
[`ScanningBackend`][pashe.backends.ScanningBackend] instead, or
[`AsyncScanningBackend`][pashe.backends.AsyncScanningBackend], and implement
[`delete_starting_with`][pashe.backends.ScanningBackend.delete_starting_with] too. Its
`sparing` is the start of keys it leaves, such as those of pashe itself:
[`cache.delete_all()`](../cache/tags.md#delete_all) needs it.

## `without_copies`

Does your backend keep copies of another one, as a near cache does? Override
[`without_copies`][pashe.backends.Backend.without_copies] to give the one under the copies. Locks, rate limits and the
load locks of a cache live there: a copy of a lock or a count would be wrong in every other process. Any other backend
leaves it as it is, and gives itself.

## Atomicity

Each method has to be atomic, because several processes call it on the same key at once.
