# Codecs

A backend stores bytes, so every value your cache keeps has to turn into bytes and back. That's a
codec's job. The return annotation of a cached function tells the codec which type to rebuild.

!!! abstract "API Reference"

    [`Codec`][pashe.codecs.Codec]

You give a codec to a cache as its [`codec`][pashe.Cache(codec)], and every value that cache stores goes through it.

## Which codec to take

| Codec | Your functions return | Rebuilds the type | Stored as |
| --- | --- | --- | --- |
| [`JsonCodec`](json.md), the default | what JSON holds: `dict`s, `list`s, `TypedDict`s | no | JSON |
| [`MsgspecMsgpackCodec`](msgspec.md#msgspecmsgpackcodec) | dataclasses, `TypedDict`s, `msgspec.Struct`s | yes | MessagePack |
| [`MsgspecJsonCodec`](msgspec.md#msgspecjsoncodec) | the same, and other services read the values | yes | JSON |
| [`PydanticCodec`](pydantic.md) | pydantic models, anything a `TypeAdapter` takes | yes | JSON |
| [`OrjsonCodec`](orjson.md) | what JSON holds, and a lot of it | no | JSON |
| [`PickleCodec`](pickle.md) | any object, read by Python alone | yes | signed pickle |
| [your own](custom.md) | a format none of these writes | as you write it | as you write it |

One function under each codec. Look at what comes back, and how many bytes are saved:

=== "JsonCodec"

    === "Sync"

        ```python hl_lines="30"
        --8<-- "codecs/json_sync.py"


        --8<-- "codecs/json_sync.use"
        ```

    === "Async"

        ```python hl_lines="33"
        --8<-- "codecs/json_async.py"


        --8<-- "codecs/json_async.use"
        ```

=== "MsgspecMsgpackCodec"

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

=== "MsgspecJsonCodec"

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

=== "PydanticCodec"

    === "Sync"

        ```python hl_lines="30 38"
        --8<-- "codecs/pydantic_sync.py"


        --8<-- "codecs/pydantic_sync.use"
        ```

    === "Async"

        ```python hl_lines="40"
        --8<-- "codecs/pydantic_async.py"


        --8<-- "codecs/pydantic_async.use"
        ```

=== "OrjsonCodec"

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

=== "PickleCodec"

    === "Sync"

        ```python hl_lines="29 38"
        --8<-- "codecs/pickle_sync.py"


        --8<-- "codecs/pickle_sync.use"
        ```

    === "Async"

        ```python hl_lines="43"
        --8<-- "codecs/pickle_async.py"


        --8<-- "codecs/pickle_async.use"
        ```

## Comparison

For what each one costs in bytes and microseconds, see
[Benchmarks](../../../deep-dive/benchmarks.md#codecs).

!!! tip "The default is the one with no dependency, not the fastest"

    `JsonCodec` needs nothing installed. If your service caches a lot, msgspec is almost four
    times faster to encode and twice as fast to decode. It also gives you your dataclasses back.
