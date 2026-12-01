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

## Parameters

- [`level`][pashe.compressors.GzipCompressor(level)]: smaller bytes for more CPU time.
- [`min_bytes`][pashe.compressors.GzipCompressor(min_bytes)]: a shorter value stays as it is. See [Small
  values](index.md#small-values).
