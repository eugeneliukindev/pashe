# get

[`get_name.get(1)`][pashe.CachedFunction.get] is not a call of the function: it reads the fresh
result and loads nothing. It's
`None` when there's none, and `get_name(1)` loads then.

!!! abstract "API Reference"

    [`CachedFunction.get`][pashe.CachedFunction.get]

=== "Sync"

    ```python
    --8<-- "methods/get_sync.py"


    --8<-- "methods/get_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/get_async.py"


    --8<-- "methods/get_async.use"
    ```
