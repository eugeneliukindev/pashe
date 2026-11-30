# OrjsonCodec

If your values are plain JSON data, [`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec] encodes
and decodes them faster.

!!! abstract "API Reference"

    [`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec]

=== "Sync"

    ```python hl_lines="28 31"
    --8<-- "codecs/orjson_sync.py"


    --8<-- "codecs/orjson_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "codecs/orjson_async.py"


    --8<-- "codecs/orjson_async.use"
    ```

It reads back the same types as `JsonCodec`, `dict`s and `list`s. So it refuses the same return
types when you decorate the function.
