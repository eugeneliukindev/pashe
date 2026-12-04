# Custom compressor

```python
from pashe.compressors import Compressor
```

[`Compressor`][pashe.compressors.Compressor] is the base class of a compressor of your own.

## Basic usage

Need an algorithm no compressor of pashe has? Subclass it and write [`compress`][pashe.compressors.Compressor.compress]
and [`decompress`][pashe.compressors.Compressor.decompress], which raises
[`CompressorError`](../../../errors/backends.md#compressorerror) for what it can't restore.

=== "Sync"

    ```python hl_lines="6-9 27-28 40"
    --8<-- "codecs/custom_compressor_sync.py"

    --8<-- "codecs/custom_compressor_sync.use"
    ```

=== "Async"

    ```python hl_lines="8-11 30-31 43"
    --8<-- "codecs/custom_compressor_async.py"

    --8<-- "codecs/custom_compressor_async.use"
    ```

!!! warning "It compresses small values too"

    Its [`min_bytes`][pashe.compressors.Compressor.min_bytes] is `0` unless you set it, so every value is compressed:
    see [Small values](index.md#small-values).
