# Custom codec

```python
from pashe.codecs import Codec
```

[`Codec`][pashe.codecs.Codec] is the base class of a codec of your own.

## Basic usage

Need a format no codec of pashe writes? Subclass it.

=== "Sync"

    ```python hl_lines="4-7 30 49"
    --8<-- "codecs/custom_sync.py"

    --8<-- "codecs/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-9 33 52"
    --8<-- "codecs/custom_async.py"

    --8<-- "codecs/custom_async.use"
    ```

!!! tip "Write `validate`"

    [`validate`][pashe.codecs.Codec.validate] refuses a type your codec can't give back, right when you decorate the
    function. Without it, you only find a wrong type when a value is read.
