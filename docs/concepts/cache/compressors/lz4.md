# LZ4Compressor

[`LZ4Compressor`][pashe.contrib.lz4.LZ4Compressor] shrinks values several times faster than zstd, and less.

| | |
| --- | --- |
| Import | `from pashe.contrib.lz4 import LZ4Compressor` |
| Needs | the `lz4` extra, which brings `cramjam` |

## Basic usage

Take it when the time of a call counts more than the bytes, such as for hot keys:

=== "Sync"

    ```python hl_lines="28"
    --8<-- "codecs/lz4_sync.py"

    --8<-- "codecs/lz4_sync.use"
    ```

=== "Async"

    ```python hl_lines="31"
    --8<-- "codecs/lz4_async.py"

    --8<-- "codecs/lz4_async.use"
    ```

## Parameters

### `min_bytes`

A shorter value stays as it is: see [`min_bytes`](index.md#min_bytes).
