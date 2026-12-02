# OrjsonCodec

[`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec] stores JSON, fast.

!!! note ""

    Needs the `orjson` extra.

## Basic usage

If your values are plain JSON data, it encodes
and decodes them faster.

=== "Sync"

    ```python hl_lines="6 28 31"
    --8<-- "codecs/orjson_sync.py"

    --8<-- "codecs/orjson_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 34"
    --8<-- "codecs/orjson_async.py"

    --8<-- "codecs/orjson_async.use"
    ```

It reads back the same types as `JSONCodec`, `dict`s and `list`s. So it refuses the same return
types when you decorate the function.
