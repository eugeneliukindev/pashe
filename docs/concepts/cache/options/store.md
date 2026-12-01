# Store

```python
from pashe.options import Store
```

[`Store`][pashe.options.Store] tells which results are stored.

Needs: a function under [`@cache`](../cached.md), [`@cache.batch`](../batch.md) or [values](../values.md).

## Basic usage

By default, pashe stores every result. Some aren't worth keeping: an order is final once it's done, and until then its
status changes. `when` stores only the results it returns true for:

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

```text title="Timeline"
call       order 1       order 1       order 2       order 2
cache      empty         done          empty         empty
SQL        SELECT                      SELECT        SELECT
result     MISS          HIT           MISS          MISS
           stored                      not stored    not stored
-----------+-------------+-------------+-------------+-------------> time
```

## Parameters

| Name | What it is |
| --- | --- |
| [`when`](#when) | a function of the result |
| [`slower_than`](#slower_than) | how long its load took |
| [`max_bytes`](#max_bytes) | how large it is |

## `when`

[`when`][pashe.options.Store(when)] gets the result, and it is stored if `when` returns true, as in
[Basic usage](#basic-usage).

## `slower_than`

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

```text title="Timeline"
call       done          done          pending       pending
cache      empty         1             empty         empty
SQL        SELECT                      SELECT        SELECT
result     MISS          HIT           MISS          MISS
           stored                      not stored    not stored
-----------+-------------+-------------+-------------+-------------> time
```

## `max_bytes`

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

## Results left out

The call still returns a result that's left out, and reports `MISS`.

## Writes by hand

The rule holds however a result gets in:

1. If `when` refuses a result from `get_order.set(order, 1)` or `refresh`, the stored one is dropped
   rather than kept, and so is one over `max_bytes`.
2. `set` loads nothing, so `slower_than` doesn't apply to it.

## Items of a batch

In a batch, `when` and `max_bytes` are checked for each item,
and `slower_than` against the load of the whole batch.
