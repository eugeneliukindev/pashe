# GzipCompressor

[`GzipCompressor`][pashe.compressors.GzipCompressor] shrinks values, with nothing to install.
Values of a few kilobytes take memory in Redis and bytes on the network.
gzip takes less of both.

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
