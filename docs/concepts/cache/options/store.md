# What to store

[`Store`][pashe.options.Store] tells which results are stored.

Give it to `Cache(...)` for every function of the cache, or to `@cache(...)` for one: see
[where each option goes](index.md#where-each-option-goes).

## Basic usage

By default, pashe stores every result. Some aren't worth storing: an order is final once it's done, and until then its
status changes. `when` stores only the results it returns true for:

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "caching_functions/store_when_sync.py"

    --8<-- "caching_functions/store_when_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "caching_functions/store_when_async.py"

    --8<-- "caching_functions/store_when_async.use"
    ```

## Pick the results to store

[`when`][pashe.options.Store(when)] gets the result, and it is stored if `when` returns true, as in
[Basic usage](#basic-usage).

## Store only slow loads

A result the source returns fast is cheap to refresh, so you'd rather keep the room in the cache for
the slow ones. [`slower_than`][pashe.options.Store(slower_than)] stores only the results whose load
took at least that long.

=== "Sync"

    ```python hl_lines="5-7 29 32"
    --8<-- "caching_functions/store_slower_than_sync.py"

    --8<-- "caching_functions/store_slower_than_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32 35"
    --8<-- "caching_functions/store_slower_than_async.py"

    --8<-- "caching_functions/store_slower_than_async.use"
    ```

## Leave out large results

One huge result, such as a report of a whole year, can take the room of thousands of small ones and
evict them all. [`max_bytes`][pashe.options.Store(max_bytes)] stores only results whose payload,
encoded and compressed, takes at most that many bytes: `Store(max_bytes=512 * 1024)`. A larger one
is returned and not stored, so the next call loads it again.

=== "Sync"

    ```python hl_lines="4-6 23 26"
    --8<-- "options/max_bytes_sync.py"

    --8<-- "options/max_bytes_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 26 29"
    --8<-- "options/max_bytes_async.py"

    --8<-- "options/max_bytes_async.use"
    ```

## Results left out

!!! note

    The call still returns a result that's left out, and reports `MISS`.

## Writes by hand

The rule holds however a result gets in:

1. If `when` refuses a result from `get_order.set(order, 1)` or `refresh`, the stored one is dropped
   rather than kept, and so is one over `max_bytes`.
2. `set` loads nothing, so `slower_than` doesn't apply to it.

## Batch items

In a batch, `when` and `max_bytes` are checked for each item,
and `slower_than` against the load of the whole batch.
