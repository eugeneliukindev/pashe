# Custom compressor

```python
from pashe.compressors import Compressor
```

[`Compressor`][pashe.compressors.Compressor] is the base class of a compressor of your own.

## Basic usage

Need an algorithm no compressor of pashe has? Subclass it and write [`compress`][pashe.compressors.Compressor.compress]
and [`decompress`][pashe.compressors.Compressor.decompress], which raises
[`CompressorError`](../../../errors/backends.md#compressorerror) for what it can't restore. Watch its
[`min_bytes`][pashe.compressors.Compressor.min_bytes]: it's `0` unless you set it, so your compressor compresses every
value, small ones too.

=== "Sync"

    ```python hl_lines="8 27-28 40"
    --8<-- "codecs/custom_compressor_sync.py"

    --8<-- "codecs/custom_compressor_sync.use"
    ```

=== "Async"

    ```python hl_lines="10 30-31 43"
    --8<-- "codecs/custom_compressor_async.py"

    --8<-- "codecs/custom_compressor_async.use"
    ```
