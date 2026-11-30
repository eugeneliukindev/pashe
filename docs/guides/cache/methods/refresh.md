# refresh

[`get_name.refresh(1)`][pashe.CachedFunction.refresh] runs the function now, whatever is stored, and stores what it returns.

!!! abstract "API Reference"

    [`CachedFunction.refresh`][pashe.CachedFunction.refresh]

=== "Sync"

    ```python
    --8<-- "methods/refresh_sync.py"


    --8<-- "methods/refresh_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/refresh_async.py"


    --8<-- "methods/refresh_async.use"
    ```

## Errors

When [`refresh`][pashe.CachedFunction.refresh] fails, its error reaches you, and the stored result stays.
