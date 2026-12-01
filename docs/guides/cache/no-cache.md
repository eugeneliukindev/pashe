# no_cache

[`no_cache`][pashe.no_cache] makes the calls of a block load.
Inside `with pashe.no_cache()`, every cached call loads, and stores what it loaded for
the calls after the block. [`honor_no_cache`](../http/cache-headers.md#asking-for-fresh-data) does this for a
request that asks for fresh data.

=== "Sync"

    ```python hl_lines="46"
    --8<-- "methods/no_cache_sync.py"

    --8<-- "methods/no_cache_sync.use"
    ```

=== "Async"

    ```python hl_lines="49"
    --8<-- "methods/no_cache_async.py"

    --8<-- "methods/no_cache_async.use"
    ```
