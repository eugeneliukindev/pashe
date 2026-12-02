# Codecs

```python
from pashe.codecs import BytesCodec, JSONCodec, PickleCodec
```

A backend stores bytes, so every value your cache stores has to turn into bytes and back. That's a
codec's job. The return annotation of a cached function tells the codec which type to rebuild.

```mermaid
flowchart LR
    result([your result]) --> codec[codec] --> compressor[compressor] --> cipher[cipher] --> backend[(backend)]
```

A read goes the other way: the cipher decrypts, the compressor expands, and the codec rebuilds the type.

You give a codec to a cache as its [`codec`][pashe.Cache(codec)], and every value that cache stores goes through it, or
to [one function](../cached.md#codec).

## Choosing a codec

| Codec | Your functions return | Rebuilds the type | Stored as |
| --- | --- | --- | --- |
| [`JSONCodec`](json.md), the default | what JSON holds: `dict`s, `list`s, `TypedDict`s | no | JSON |
| [`MsgspecMsgpackCodec`](msgspec-msgpack.md) | dataclasses, `TypedDict`s, `msgspec.Struct`s | yes | MessagePack |
| [`MsgspecJSONCodec`](msgspec-json.md) | the same, and other services read the values | yes | JSON |
| [`PydanticCodec`](pydantic.md) | pydantic models, anything a `TypeAdapter` takes | yes | JSON |
| [`OrjsonCodec`](orjson.md) | what JSON holds, and a lot of it | no | JSON |
| [`BytesCodec`](bytes.md) | `bytes` or `str`, such as images and pages | yes | the bytes |
| [`PickleCodec`](pickle.md) | any object, read by Python alone | yes | signed pickle |
| [your own](codec.md) | a format none of these writes | as you write it | as you write it |

## Comparison

For what each one costs in bytes and microseconds, see
[Benchmarks](../../../deep-dive/benchmarks.md#codecs).

!!! tip "The default is the one with no dependency, not the fastest"

    `JSONCodec` needs nothing installed. If your service caches a lot, msgspec is almost four
    times faster to encode and twice as fast to decode. It also gives you your dataclasses back.
