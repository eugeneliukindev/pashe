# slower_than

A result the source returns fast is cheap to refresh, so you'd rather keep the room in the cache for
the slow ones. [`slower_than`][pashe.options.Store(slower_than)] stores only the results whose load
took at least that long.

!!! abstract "API Reference"

    [`slower_than`][pashe.options.Store(slower_than)]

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
