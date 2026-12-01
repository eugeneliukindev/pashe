# MsgspecJSONCodec

```python
from pashe.contrib.msgspec import MsgspecJSONCodec
```

[`MsgspecJSONCodec`][pashe.contrib.msgspec.MsgspecJSONCodec] stores JSON, for when other services read the values
too, or you do with `redis-cli`. It rebuilds the types [`MsgspecMsgpackCodec`](msgspec-msgpack.md) does.

Needs: the `msgspec` extra.

## Basic usage

=== "Sync"

    ```python
    --8<-- "codecs/msgspec_json_sync.py"

    --8<-- "codecs/msgspec_json_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "codecs/msgspec_json_async.py"

    --8<-- "codecs/msgspec_json_async.use"
    ```
