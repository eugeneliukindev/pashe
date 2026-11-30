# Custom backend

A backend of your own keeps entries in any store that holds bytes.

## Methods

Subclass [`Backend`][pashe.backends.Backend], or [`AsyncBackend`][pashe.backends.AsyncBackend], and
implement its abstract methods: `get_many`, `set_many`, `add`, `delete`, `incr`, `expire`,
`ttl`, `delete_if_equals`, `expire_if_equals`, `ping` and `close`, or `aclose` on `AsyncBackend`.
`get` and `set` go through the batch methods, and `delete_many` through `delete`, unless you write
faster ones.

The cache passes arguments by position, and `ttl` by name to `set`, `set_many`, `add` and `incr`, so
you can name the other parameters as you like.

### What needs each method

Some part of a cache uses every method:

- entries need the reads and writes;
- tags need `add`, `set_many` and `expire`;
- locks, and the load lock of [`Stampede.lock_for`](../options/stampede.md#lock_for),
need `add`, `delete_if_equals` and
  `expire_if_equals`;
- rate limits need `incr`, `expire` and `ttl`.

## `delete_starting_with`

Can your store find its keys by how they start? Subclass
[`ScanningBackend`][pashe.backends.ScanningBackend] instead, or
[`AsyncScanningBackend`][pashe.backends.AsyncScanningBackend], and implement
[`delete_starting_with`][pashe.backends.ScanningBackend.delete_starting_with] too. Its
`sparing` is the start of keys it leaves, such as those of pashe itself:
[`cache.delete_all()`](../cache/invalidation/invalidate-all.md#delete_all) needs it.

## Atomicity

Each method has to be atomic, because several processes call it on the same key at once.
