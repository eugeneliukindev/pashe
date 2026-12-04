# Bytes

```python
from pashe.codecs import BytesCodec
```

JSON would only put a page, which is text already, in quotes and escape it.
[`BytesCodec`][pashe.codecs.BytesCodec] stores `bytes` and `str` as they are, such as an image or a rendered page.

## Basic usage

Give it to the cache as its `codec`:

=== "Sync"

    ```python hl_lines="4-6 28 32"
    --8<-- "codecs/bytes_sync.py"

    --8<-- "codecs/bytes_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 35"
    --8<-- "codecs/bytes_async.py"

    --8<-- "codecs/bytes_async.use"
    ```

## How it works

The return annotation is exactly `bytes` or `str`, and says which one comes back. Any other is refused when you decorate
the function.

!!! tip "Only a few functions return text?"

    Give `BytesCodec` to [those alone](../options/index.md#store-a-function-in-its-own-format).
