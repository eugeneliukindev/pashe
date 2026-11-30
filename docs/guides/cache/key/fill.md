# fill

[`cache.fill`][pashe.Cache.fill] fills in a template the way the cache does, digests too.
Use it to find an entry yourself, such as with `redis-cli`.

!!! abstract "API Reference"

    [`Cache.fill`][pashe.Cache.fill]

=== "Sync"

    ```python hl_lines="25"
    --8<-- "caching_functions/digests_sync.py"


    --8<-- "caching_functions/digests_sync.use"
    ```

=== "Async"

    ```python hl_lines="28"
    --8<-- "caching_functions/digests_async.py"


    --8<-- "caching_functions/digests_async.use"
    ```
