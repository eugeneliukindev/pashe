# OrjsonCodec

[`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec] stores JSON, fast: if your values are plain JSON data, it encodes
and decodes them faster.

!!! note ""

    Needs the [`orjson` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

Give it to the cache as its `codec`:

=== "Sync"

    ```python hl_lines="6 28 31"
    --8<-- "codecs/orjson_sync.py"

    --8<-- "codecs/orjson_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 31 34"
    --8<-- "codecs/orjson_async.py"

    --8<-- "codecs/orjson_async.use"
    ```

## How it works

It reads back the same types as `JSONCodec`, `dict`s and `list`s. So it refuses the same return
types when you decorate the function.
