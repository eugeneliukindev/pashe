# Custom backend

```python
from pashe.backends import AsyncBackend, Backend
```

[`Backend`][pashe.backends.Backend] is the base class of a backend of your own.
Yours may take any store that holds bytes.

Subclass [`Backend`][pashe.backends.Backend], or [`AsyncBackend`][pashe.backends.AsyncBackend], and
implement its abstract methods.
`get` and `set` go through the batch methods, and `delete_many` through `delete`, unless you write
faster ones.

!!! note

    The cache passes arguments by position, and `ttl` by name to `set`, `set_many`, `add` and `incr`, so you can name
    the other parameters as you like.

!!! warning "Each method must be atomic"

    Several processes call a method on the same key at once. A method that another call can get into the middle of
    loses writes, and lets a lock have two holders.

## Basic usage

This one stores entries in a `dict`. No other call gets in the middle of a method: the sync one holds a lock, and the
async one awaits nothing.

=== "Sync"

    ```python hl_lines="8-10 35 126 136"
    --8<-- "backends/custom_sync.py"

    --8<-- "backends/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="9-11 37 117 127"
    --8<-- "backends/custom_async.py"

    --8<-- "backends/custom_async.use"
    ```

## What needs each method

Some part of a cache uses every method:

- entries need the reads and writes;
- tags need `add`, `set_many` and `expire`, and `set_if_equals` for a soft invalidation;
- locks, and the load lock of [`Stampede.lock_ttl`](../cache/options/stampede.md#share-one-load-across-processes), need
  `add`, `delete_if_equals` and `expire_if_equals`;
- rate limits need `incr`, `expire` and `ttl`.

## Delete by the start of a key

[`delete_all`][pashe.backends.Backend.delete_all] removes every key that starts with `start`, but those that start
with `but`, such as the keys of pashe itself: [`cache.delete_all()`](../cache/tags.md#free-the-space) needs it. A store
that finds its keys by how they start does it at once; one that can't walks every key it holds, as
[memcached](memcached-backend.md#delete-all-entries) does, slowly but by the contract.

## Keep copies of another backend

Does your backend keep copies of another one, as a near cache does? Override
[`without_copies`][pashe.backends.Backend.without_copies] to give the one under the copies. Locks, rate limits and the
load locks of a cache live there: a copy of a lock or a count would be wrong in every other process. Any other backend
leaves it as it is, and gives itself.
