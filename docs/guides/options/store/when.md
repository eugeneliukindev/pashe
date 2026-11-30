# when

An order is final once it's done. Until then its status changes, so a cached order would show an
old status. [`when`][pashe.options.Store(when)] stores only the results it returns true for.

!!! abstract "API Reference"

    [`when`][pashe.options.Store(when)]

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
