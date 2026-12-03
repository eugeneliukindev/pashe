# Compression

```python
from pashe.compressors import GzipCompressor, NoOpCompressor
from pashe.contrib.lz4 import LZ4Compressor
from pashe.contrib.zstd import ZstdCompressor
```

A compressor shrinks the codec's bytes before they're stored, the second of three steps: see
[How it works](../index.md#how-it-works). You save memory in Redis and bytes
on the network, and you pay with CPU time on every read and write.

You give a compressor to a cache as its [`compressor`][pashe.Cache(compressor)], or to
[one function](../options/index.md#shrink-the-results-of-one-function).

## No compression

[`NoOpCompressor`][pashe.compressors.NoOpCompressor] shrinks nothing, and is what a cache has unless you give it one.

## Small values

Compression can make a small value bigger. A list of one product is 87 bytes as MessagePack, but
96 bytes with zstd and 105 with gzip: the format's header costs more than it saves. That's why a
compressor only compresses values from its
[`min_bytes`][pashe.compressors.GzipCompressor(min_bytes)] up, counted in the codec's bytes.

=== "Sync"

    ```python hl_lines="5 23"
    --8<-- "codecs/min_bytes_sync.py"
    ```

=== "Async"

    ```python hl_lines="26"
    --8<-- "codecs/min_bytes_async.py"
    ```

pashe stores the compressed bytes only if they're smaller. Every other value is stored as
it is, in the same cache.

## Comparison

100 products as MessagePack take 8 693 bytes. They shrink to 631 bytes with zstd, 844 with gzip and 1 707 with LZ4. zstd
is three times faster than gzip, and LZ4 four times faster than zstd. See
[Benchmarks](../../../deep-dive/benchmarks.md#compressors).

## Choosing a compressor

| Compressor | Your values are |
| --- | --- |
| [`ZstdCompressor`](zstd.md) | kilobytes or more, such as lists and pages |
| [`LZ4Compressor`](lz4.md) | kilobytes or more, and the time of a call counts more than the bytes |
| [`GzipCompressor`](gzip.md) | kilobytes or more, and you can't have zstd |
| [`NoOpCompressor`](#no-compression), the default | up to a kilobyte |
| [your own](compressor.md) | better shrunk by an algorithm none of these has |

They leave [small values](#small-values) as they are.
