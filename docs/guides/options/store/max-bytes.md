# max_bytes

One huge result, such as a report of a whole year, can take the room of thousands of small ones and
evict them all. [`max_bytes`][pashe.options.Store(max_bytes)] stores only results whose payload,
encoded and compressed, takes at most that many bytes: `Store(max_bytes=512 * 1024)`. A larger one
is returned and not stored, so the next call loads it again.

!!! abstract "API Reference"

    [`max_bytes`][pashe.options.Store(max_bytes)]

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
