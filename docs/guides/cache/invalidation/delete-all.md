# delete_all

[`cache.delete_all()`][pashe.Cache.delete_all] removes the entries from the backend: every one
under the cache's `prefix`, or with `starting_with="report:"`, those whose key starts with
`report:`. The cache's own keys, such as its locks and rate limits, stay. It returns how many
keys it removed.

!!! abstract "API Reference"

    [`Cache.delete_all`][pashe.Cache.delete_all]

=== "Sync"

    ```python
    --8<-- "methods/delete_all_sync.py"


    --8<-- "methods/delete_all_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/delete_all_async.py"


    --8<-- "methods/delete_all_async.use"
    ```

## Cost

It's a scan of every key of the backend, a page at a time: on Redis, `SCAN` and `UNLINK`. A big
database takes a while, though no call blocks Redis for long. Only a backend that can find its
keys does it: memory, SQLite and Redis. Memcached can't, and neither can a near cache.
