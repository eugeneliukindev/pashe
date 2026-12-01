# GzipCompressor

```python
from pashe.compressors import GzipCompressor
```

[`GzipCompressor`][pashe.compressors.GzipCompressor] shrinks values with the standard library.

Needs: nothing installed.

## Basic usage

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

## Parameters

| Name | What it is |
| --- | --- |
| [`level`](#level) | smaller bytes for more CPU time |
| [`min_bytes`](index.md#min_bytes) | a shorter value stays as it is |

## `level`

[`level`][pashe.compressors.GzipCompressor(level)] is from 1, the fastest, to 9, the smallest.
