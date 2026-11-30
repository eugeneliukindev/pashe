# GzipCompressor

Values of a few kilobytes take memory in Redis and bytes on the network.
[`GzipCompressor`][pashe.compressors.GzipCompressor] shrinks them, and you don't need to install
anything.

!!! abstract "API Reference"

    [`GzipCompressor`][pashe.compressors.GzipCompressor]

=== "Sync"

    ```python hl_lines="6"
    --8<-- "codecs/gzip_sync.py"


    --8<-- "codecs/gzip_sync.use"
    ```

=== "Async"

    ```python hl_lines="6"
    --8<-- "codecs/gzip_async.py"


    --8<-- "codecs/gzip_async.use"
    ```
