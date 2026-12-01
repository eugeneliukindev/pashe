# Store

[`Store`][pashe.options.Store] tells which results are stored.
By default, pashe stores every result. It keeps
out the results that aren't worth keeping: one that [will change soon](#when),
or one the source [returns fast anyway](#slower_than).

## How it works

### Results left out

The call still returns a result that's left out, and reports `MISS`.

#### Writes by hand

The rule holds however a result gets in:

1. If `when` refuses a result from `get_order.set(order, 1)` or `refresh`, the stored one is dropped
   rather than kept, and so is one over `max_bytes`.
2. `set` loads nothing, so `slower_than` doesn't apply to it.

#### Items of a batch

In a batch, `when` and `max_bytes` are checked for each item,
and `slower_than` against the load of the whole batch.

## Parameters

### `when`

An order is final once it's done. Until then its status changes, so a cached order would show an
old status. [`when`][pashe.options.Store(when)] stores only the results it returns true for.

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

```text title="Who is asked"
order 1   MISS   you ---> cache ---> database    done: stored
order 1   HIT    you ---> cache                  done
order 2   MISS   you ---> cache ---> database    pending: not stored
order 2   MISS   you ---> cache ---> database    pending: not stored
```

### `slower_than`

A result the source returns fast is cheap to refresh, so you'd rather keep the room in the cache for
the slow ones. [`slower_than`][pashe.options.Store(slower_than)] stores only the results whose load
took at least that long.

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

```text title="Who is asked"
done      MISS   you ---> cache ---> database    took 0.2 s: stored
done      HIT    you ---> cache                  1
pending   MISS   you ---> cache ---> database    fast: not stored
pending   MISS   you ---> cache ---> database    fast: not stored
```

### `max_bytes`

One huge result, such as a report of a whole year, can take the room of thousands of small ones and
evict them all. [`max_bytes`][pashe.options.Store(max_bytes)] stores only results whose payload,
encoded and compressed, takes at most that many bytes: `Store(max_bytes=512 * 1024)`. A larger one
is returned and not stored, so the next call loads it again.

=== "Sync"

    ```python hl_lines="26"
    --8<-- "options/max_bytes_sync.py"

    --8<-- "options/max_bytes_sync.use"
    ```

=== "Async"

    ```python hl_lines="29"
    --8<-- "options/max_bytes_async.py"

    --8<-- "options/max_bytes_async.use"
    ```
