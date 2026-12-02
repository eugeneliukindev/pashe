# BytesCodec

```python
from pashe.codecs import BytesCodec
```

[`BytesCodec`][pashe.codecs.BytesCodec] stores `bytes` and `str` as they are, such as an image or a rendered page.

## Basic usage

A page is text already: JSON would only put it in quotes and escape it.

=== "Sync"

    ```python hl_lines="6 28 32"
    --8<-- "codecs/bytes_sync.py"

    --8<-- "codecs/bytes_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 31 35"
    --8<-- "codecs/bytes_async.py"

    --8<-- "codecs/bytes_async.use"
    ```

The return annotation is exactly `bytes` or `str`, and says which one comes back. Any other is refused when you decorate
the function. Only a few functions return text? Give it to [those alone](../cached.md#codec).
