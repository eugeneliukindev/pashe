# ZstdCompressor

[`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor] is faster than gzip for the same size.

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

## Parameters

- [`level`][pashe.contrib.zstd.ZstdCompressor(level)]: smaller bytes for more CPU time.
- [`min_bytes`][pashe.contrib.zstd.ZstdCompressor(min_bytes)]: a shorter value stays as it is. See [Small
  values](index.md#small-values).
