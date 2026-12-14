# orjson

[`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec] stores JSON faster than `JSONCodec`, for values that are
plain JSON data.

!!! note ""

    The [`orjson` extra](../../../installation.md#codecs-compression-and-encryption) installs
    [`meteorjson`](https://github.com/trailofbits/meteorjson), a security-patched fork of `orjson`.

## Basic usage

Give it to the cache as its `codec`:

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "codecs/orjson_sync.py"

    --8<-- "codecs/orjson_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "codecs/orjson_async.py"

    --8<-- "codecs/orjson_async.use"
    ```

## How it works

It reads values back as `JSONCodec` does, so it [refuses the same return types](json.md#refused-types).
