# Compressors

A compressor shrinks the codec's bytes before they're stored. You save memory in Redis and bytes
on the network, and you pay with CPU time on every read and write.

!!! abstract "API Reference"

    [`Compressor`][pashe.compressors.Compressor] -
    [`NoOpCompressor`][pashe.compressors.NoOpCompressor]

You give a compressor to a cache as its [`compressor`][pashe.Cache(compressor)].

## Which compressor to take

| Compressor | Your values are |
| --- | --- |
| none, the default | up to a kilobyte |
| [`ZstdCompressor`](zstd.md) | kilobytes or more, such as lists and pages |
| [`GzipCompressor`](gzip.md) | the same, and you can't have zstd |
| [your own](custom.md) | better shrunk by an algorithm none of these has |

Both leave [small values](#min_bytes) as they are.

A list of 300 products under each. Look at how many bytes are saved:

=== "No compressor"

    === "Sync"

        ```python
        --8<-- "codecs/none_sync.py"


        --8<-- "codecs/none_sync.use"
        ```

    === "Async"

        ```python
        --8<-- "codecs/none_async.py"


        --8<-- "codecs/none_async.use"
        ```

=== "GzipCompressor"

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

=== "ZstdCompressor"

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

## `min_bytes`

Compression can make a small value bigger. A list of one product is 87 bytes as MessagePack, but
96 bytes with zstd and 105 with gzip: the format's header costs more than it saves. That's why a
compressor only compresses values from its
[`min_bytes`][pashe.compressors.GzipCompressor(min_bytes)] up, counted in the codec's bytes.

=== "Sync"

    ```python hl_lines="5"
    --8<-- "codecs/min_bytes_sync.py"
    ```

=== "Async"

    ```python hl_lines="5"
    --8<-- "codecs/min_bytes_async.py"
    ```

A compressor keeps the compressed bytes only if they're smaller. Every other value is stored as
it is, in the same cache.

## Comparison

100 products as MessagePack take 8 693 bytes. They shrink to 631 bytes with zstd and 844 with
gzip, and zstd is three times faster. See [Benchmarks](../../../deep-dive/benchmarks.md#compressors).
