# Custom codec

```python
from pashe.codecs import Codec
```

[`Codec`][pashe.codecs.Codec] is the base class of a codec of your own.

## Basic usage

Need a format no codec of pashe writes? Subclass it. Its
[`validate`][pashe.codecs.Codec.validate] refuses a type it can't give back, right when you
decorate the function. Without it, you only find a wrong type when a value is read.

=== "Sync"

    ```python hl_lines="6 30 49"
    --8<-- "codecs/custom_sync.py"

    --8<-- "codecs/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 33 52"
    --8<-- "codecs/custom_async.py"

    --8<-- "codecs/custom_async.use"
    ```
