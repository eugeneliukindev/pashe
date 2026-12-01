# delete

- API: [`CachedFunction.delete`][pashe.CachedFunction.delete]
  { .pashe-api }

One result is wrong: `get_name.delete(1)` removes it, and the next call loads.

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
