# pashe.compressors

```python
from pashe.compressors import Compressor, GzipCompressor, NoOpCompressor
from pashe.contrib.zstd import ZstdCompressor
```

A compressor shrinks the codec's bytes before they're stored. You save memory in Redis and bytes
on the network, and you pay with CPU time on every read and write.

You give a compressor to a cache as its [`compressor`][pashe.Cache(compressor)].

## Which compressor to take

| Compressor | Your values are |
| --- | --- |
| none, the default | up to a kilobyte |
| [`ZstdCompressor`](#zstdcompressor) | kilobytes or more, such as lists and pages |
| [`GzipCompressor`](#gzipcompressor) | the same, and you can't have zstd |
| [your own](#compressor) | better shrunk by an algorithm none of these has |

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

## Parameters

| Name | What it is |
| --- | --- |
| [`level`](#level) | smaller bytes for more CPU time |
| [`min_bytes`](#min_bytes) | a shorter value stays as it is |

## `GzipCompressor`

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

## `ZstdCompressor`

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

## `NoOpCompressor`

[`NoOpCompressor`][pashe.compressors.NoOpCompressor] shrinks nothing, and is what a cache has unless you give it one.

## `level`

gzip takes it from 1, the fastest, to 9, the smallest; zstd from 1 to 22. A higher one makes smaller bytes and takes
longer.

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

## `Compressor`

[`Compressor`][pashe.compressors.Compressor] is the base class of a compressor of your own.
Need an algorithm none of these has? Subclass it and write
[`compress`][pashe.compressors.Compressor.compress] and [`decompress`][pashe.compressors.Compressor.decompress]. Watch
its [`min_bytes`][pashe.compressors.Compressor.min_bytes]: it's `0` unless you set it, so your
compressor compresses every value, small ones too.

=== "Sync"

    ```python hl_lines="40"
    --8<-- "codecs/custom_compressor_sync.py"

    --8<-- "codecs/custom_compressor_sync.use"
    ```

=== "Async"

    ```python hl_lines="43"
    --8<-- "codecs/custom_compressor_async.py"

    --8<-- "codecs/custom_compressor_async.use"
    ```

## Comparison

100 products as MessagePack take 8 693 bytes. They shrink to 631 bytes with zstd and 844 with
gzip, and zstd is three times faster. See [Benchmarks](../../deep-dive/benchmarks.md#compressors).
