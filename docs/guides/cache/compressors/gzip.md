# GzipCompressor

- API: [`GzipCompressor`][pashe.compressors.GzipCompressor]
  { .pashe-api }

Values of a few kilobytes take memory in Redis and bytes on the network.
`GzipCompressor` shrinks them, and you don't need to install
anything.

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
