# ZstdCompressor

```python
from pashe.contrib.zstd import ZstdCompressor
```

[`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor] shrinks values, faster than gzip for the same size.

Needs: the `zstd` extra before Python 3.14.

## Basic usage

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

It uses `compression.zstd` from Python 3.14, and on older Pythons the backport, which `"pashe[zstd]"` installs.

## Parameters

| Name | What it is |
| --- | --- |
| [`level`](#level) | smaller bytes for more CPU time |
| [`min_bytes`](index.md#min_bytes) | a shorter value stays as it is |

## `level`

[`level`][pashe.contrib.zstd.ZstdCompressor(level)] is from 1 to 22. A higher one makes smaller bytes and takes longer.
