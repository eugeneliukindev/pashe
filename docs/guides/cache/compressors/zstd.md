# ZstdCompressor

[`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor] is faster than gzip for the same size.

!!! abstract "API Reference"

    [`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor]

=== "Sync"

    ```python hl_lines="6"
    --8<-- "codecs/zstd_sync.py"


    --8<-- "codecs/zstd_sync.use"
    ```

=== "Async"

    ```python hl_lines="6"
    --8<-- "codecs/zstd_async.py"


    --8<-- "codecs/zstd_async.use"
    ```

It uses `compression.zstd` from Python 3.14. On older Pythons it uses the backport, which
`"pashe[zstd]"` installs.
