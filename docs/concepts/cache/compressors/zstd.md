# ZstdCompressor

[`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor] shrinks values, faster than gzip for the same size.

!!! note ""

    Needs the [`zstd` extra](../../../installation.md#codecs-compression-and-encryption) before Python 3.14.

## Basic usage

=== "Sync"

    ```python hl_lines="6 23"
    --8<-- "codecs/zstd_sync.py"

    --8<-- "codecs/zstd_sync.use"
    ```

=== "Async"

    ```python hl_lines="6 8 26"
    --8<-- "codecs/zstd_async.py"

    --8<-- "codecs/zstd_async.use"
    ```

It uses `compression.zstd` from Python 3.14, and on older Pythons the backport, which `"pashe[zstd]"` installs.

## Parameters

### `level`

[`level`][pashe.contrib.zstd.ZstdCompressor(level)] is from 1 to 22. A higher one makes smaller bytes and takes longer.

### `min_bytes`

[`min_bytes`][pashe.contrib.zstd.ZstdCompressor(min_bytes)]: a shorter value stays as it is: see
[`min_bytes`](index.md#min_bytes).
