# Store

By default, pashe stores every result. [`Store`][pashe.options.Store], from `pashe.options`, keeps
out the results that aren't worth keeping: one that [will change soon](#when),
or one the source [returns fast anyway](#slower_than).

## Which rule to take

=== "when"

    Store what is worth it: an order that is done.

    === "Sync"

        ```python hl_lines="31"
        --8<-- "caching_functions/store_when_sync.py"


        --8<-- "caching_functions/store_when_sync.use"
        ```

    === "Async"

        ```python hl_lines="34"
        --8<-- "caching_functions/store_when_async.py"


        --8<-- "caching_functions/store_when_async.use"
        ```

=== "slower_than"

    Store what took long to get.

    === "Sync"

        ```python hl_lines="32"
        --8<-- "caching_functions/store_slower_than_sync.py"


        --8<-- "caching_functions/store_slower_than_sync.use"
        ```

    === "Async"

        ```python hl_lines="35"
        --8<-- "caching_functions/store_slower_than_async.py"


        --8<-- "caching_functions/store_slower_than_async.use"
        ```

## `when`

An order is final once it's done. Until then its status changes, so a cached order would show an
old status. [`when`][pashe.options.Store(when)] stores only the results it returns true for.

## `slower_than`

A result the source returns fast is cheap to refresh, so you'd rather keep the room in the cache for
the slow ones. [`slower_than`][pashe.options.Store(slower_than)] stores only the results whose load
took at least that long.

## `max_bytes`

One huge result, such as a report of a whole year, can take the room of thousands of small ones and
evict them all. [`max_bytes`][pashe.options.Store(max_bytes)] stores only results whose payload,
encoded and compressed, takes at most that many bytes: `Store(max_bytes=512 * 1024)`. A larger one
is returned and not stored, so the next call loads it again.

## Results left out

The call still returns a result that's left out, and reports `MISS`.

### Writes by hand

The rule holds however a result gets in:

1. If `when` refuses a result from `get_order.set(order, 1)` or `refresh`, the stored one is dropped
   rather than kept, and so is one over `max_bytes`.
2. `set` loads nothing, so `slower_than` doesn't apply to it.

### Items of a batch

In a batch, `when` and `max_bytes` are checked for each item,
and `slower_than` against the load of the whole batch.
