# GzipCompressor

[`GzipCompressor`][pashe.compressors.GzipCompressor] shrinks values with the standard library.

## Basic usage

=== "Sync"

    ```python hl_lines="6 23"
    --8<-- "codecs/gzip_sync.py"

    --8<-- "codecs/gzip_sync.use"
    ```

=== "Async"

    ```python hl_lines="6 8 26"
    --8<-- "codecs/gzip_async.py"

    --8<-- "codecs/gzip_async.use"
    ```

## Parameters

### `level`

[`level`][pashe.compressors.GzipCompressor(level)] is from 1, the fastest, to 9, the smallest.

### `min_bytes`

[`min_bytes`][pashe.compressors.GzipCompressor(min_bytes)]: a shorter value stays as it is: see
[`min_bytes`](index.md#min_bytes).
