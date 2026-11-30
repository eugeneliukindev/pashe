# delete

One result is wrong: [`get_name.delete(1)`][pashe.CachedFunction.delete] removes it, and the next call loads.

!!! abstract "API Reference"

    [`CachedFunction.delete`][pashe.CachedFunction.delete]

=== "Sync"

    ```python
    --8<-- "methods/delete_sync.py"


    --8<-- "methods/delete_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/delete_async.py"


    --8<-- "methods/delete_async.use"
    ```

One write makes several results wrong? [Tags](../invalidation/tags.md) find them all.
