# Compressors

A compressor shrinks the codec's bytes before they're stored. You save memory in Redis and bytes
on the network, and you pay with CPU time on every read and write.

| The problem | The compressor | Install |
| --- | --- | --- |
| values of kilobytes fill Redis and the network | [`GzipCompressor`](#gzipcompressor) | nothing |
| the same, faster for the same size | [`ZstdCompressor`](#zstdcompressor) | `"pashe[zstd]"` before Python 3.14 |
| a small value grows when it's compressed | [`min_bytes`](#small-values-are-stored-as-they-are) | nothing |
| an algorithm of your own | [a `Compressor` of your own](#a-compressor-of-your-own) | nothing |

You give a compressor to a cache as its [`compressor`][pashe.Cache(compressor)]. Without one,
the cache stores the codec's bytes as they are.

## Which to take

| Your values are | Take | See |
| --- | --- | --- |
| up to a kilobyte | no compressor, the default | [Small values are stored as they are](#small-values-are-stored-as-they-are) |
| kilobytes or more, such as lists and pages | `ZstdCompressor` | [ZstdCompressor](#zstdcompressor) |
| kilobytes or more, and no zstd | `GzipCompressor` | [GzipCompressor](#gzipcompressor) |

## GzipCompressor

Values of a few kilobytes take memory in Redis and bytes on the network.
[`GzipCompressor`][pashe.compressors.GzipCompressor] shrinks them, and you don't need to install
anything.

=== "Sync"

    ```python hl_lines="6"
    --8<-- "codecs/gzip_sync.py"
    ```

=== "Async"

    ```python hl_lines="6"
    --8<-- "codecs/gzip_async.py"
    ```

## ZstdCompressor

[`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor] is faster than gzip for the same size.

=== "Sync"

    ```python hl_lines="6"
    --8<-- "codecs/zstd_sync.py"
    ```

=== "Async"

    ```python hl_lines="6"
    --8<-- "codecs/zstd_async.py"
    ```

It uses `compression.zstd` from Python 3.14. On older Pythons it uses the backport, which
`"pashe[zstd]"` installs.

## Small values are stored as they are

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

## A compressor of your own

Need an algorithm none of these has? Subclass [`Compressor`][pashe.compressors.Compressor]. Watch
its [`min_bytes`][pashe.compressors.Compressor.min_bytes]: it's `0` unless you set it, so your
compressor compresses every value, small ones too.

## How they compare

100 products as MessagePack take 8 693 bytes. They shrink to 631 bytes with zstd and 844 with
gzip, and zstd is three times faster. See [Benchmarks](../../deep-dive/benchmarks.md#compressors).

## Recap

- A compressor is worth it for results of kilobytes; small ones are stored as they are.
- Next: [Near cache](near-cache.md).
