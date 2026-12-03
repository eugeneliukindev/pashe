# Codecs

```python
from pashe.codecs import BytesCodec, JSONCodec, PickleCodec
```

A backend stores bytes, so every value your cache stores has to turn into bytes and back. That's a
codec's job, the first of three steps: see [How it works](../index.md#how-it-works). The return annotation of a cached
function tells the codec which type to rebuild.

You give a codec to a cache as its [`codec`][pashe.Cache(codec)], and every value that cache stores goes through it, or
to [one function](../options/index.md#store-a-function-in-its-own-format).

## Choosing a codec

| Codec | Your functions return | Rebuilds the type | Stored as |
| --- | --- | --- | --- |
| [`JSONCodec`](json.md), the default | what JSON holds: `dict`s, `list`s, `TypedDict`s | no | JSON |
| [`MsgspecMsgpackCodec`](msgspec-msgpack.md) | dataclasses, classes of attrs, `TypedDict`s, `msgspec.Struct`s | yes | MessagePack |
| [`MsgspecJSONCodec`](msgspec-json.md) | dataclasses, classes of attrs, `TypedDict`s, `msgspec.Struct`s that other services read as JSON | yes | JSON |
| [`PydanticCodec`](pydantic.md) | pydantic models, `Path`, IP addresses, anything a `TypeAdapter` takes | yes | JSON |
| [`OrjsonCodec`](orjson.md) | what JSON holds, and a lot of it | no | JSON |
| [`BytesCodec`](bytes.md) | `bytes` or `str`, such as images and pages | yes | the bytes |
| [`PickleCodec`](pickle.md) | any object, read by Python alone; an object of an ORM loses its session: see [ORM objects](types.md#orm-objects) | yes | signed pickle |
| [your own](codec.md) | a format none of these writes | as you write it | as you write it |

Each type against each codec: see the [conversion table](types.md#conversion-table).

For what each one costs in bytes and microseconds, see
[Benchmarks](../../../deep-dive/benchmarks.md#codecs).

!!! tip "The default is the one with no dependency, not the fastest"

    `JSONCodec` needs nothing installed. If your service caches a lot, msgspec is almost four
    times faster to encode and twice as fast to decode. It also gives you your dataclasses back.
