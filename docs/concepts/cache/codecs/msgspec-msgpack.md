# MsgspecMsgpackCodec

```python
from pashe.contrib.msgspec import MsgspecMsgpackCodec
```

[`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] stores MessagePack.
It's the smallest and the fastest, and only Python reads it easily.

Needs: the `msgspec` extra.

## Basic usage

Does your function return dataclasses? `JSONCodec` refuses them: JSON gives `dict`s back. This one rebuilds them.

=== "Sync"

    ```python hl_lines="29 38"
    --8<-- "codecs/msgspec_sync.py"

    --8<-- "codecs/msgspec_sync.use"
    ```

=== "Async"

    ```python hl_lines="41"
    --8<-- "codecs/msgspec_async.py"

    --8<-- "codecs/msgspec_async.use"
    ```
