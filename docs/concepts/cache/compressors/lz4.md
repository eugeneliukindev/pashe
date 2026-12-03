# LZ4Compressor

[`LZ4Compressor`][pashe.contrib.lz4.LZ4Compressor] shrinks values several times faster than zstd, and less.

!!! note ""

    Needs the [`lz4` extra](../../../installation.md#codecs-compression-and-encryption), which brings `cramjam`.

## Basic usage

Take it when the time of a call counts more than the bytes, such as for hot keys:

=== "Sync"

    ```python hl_lines="6 28"
    --8<-- "codecs/lz4_sync.py"

    --8<-- "codecs/lz4_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 31"
    --8<-- "codecs/lz4_async.py"

    --8<-- "codecs/lz4_async.use"
    ```

## Parameters

### `min_bytes`

[`min_bytes`][pashe.contrib.lz4.LZ4Compressor(min_bytes)]: a shorter value stays as it is: see
[`min_bytes`](index.md#min_bytes).
