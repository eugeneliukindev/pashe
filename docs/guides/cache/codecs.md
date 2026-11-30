# Codecs

A backend stores bytes, so every value your cache keeps has to turn into bytes and back. That's a
codec's job. The return annotation of a cached function tells the codec which type to rebuild.

You give a codec to a cache as its [`codec`][pashe.Cache(codec)], and every value that cache stores goes through it.

## Which codec to take

| Codec | Your functions return | Rebuilds the type | Stored as |
| --- | --- | --- | --- |
| [`JsonCodec`](#jsoncodec), the default | what JSON holds: `dict`s, `list`s, `TypedDict`s | no | JSON |
| [`MsgspecMsgpackCodec`](#msgspecmsgpackcodec) | dataclasses, `TypedDict`s, `msgspec.Struct`s | yes | MessagePack |
| [`MsgspecJsonCodec`](#msgspecjsoncodec) | the same, and other services read the values | yes | JSON |
| [`PydanticCodec`](#pydanticcodec) | pydantic models, anything a `TypeAdapter` takes | yes | JSON |
| [`OrjsonCodec`](#orjsoncodec) | what JSON holds, and a lot of it | no | JSON |
| [`PickleCodec`](#picklecodec) | any object, read by Python alone | yes | signed pickle |
| [your own](#custom-codec) | a format none of these writes | as you write it | as you write it |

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

## `JsonCodec`

A cache has to work with nothing extra installed. [`JsonCodec`][pashe.codecs.JsonCodec] stores
what JSON can hold, and a cache uses it when you don't pass `codec=`.

### Refused types

`JsonCodec` and `OrjsonCodec` read every value back as `dict`, `list`, `str`, numbers, `bool`
or `None`, and every `dict` key as `str`. Say your function returns another type anywhere
inside: a dataclass, a pydantic model, a `tuple`, a `set`, a `list[User]`, a `User | None` or
a `dict[int, str]`. Then the decorator raises `InvalidOptionsError` when your app starts,
because the results wouldn't be the type the function promises. Give that cache
`MsgspecJsonCodec` or `PydanticCodec`: they rebuild the type.

## `MsgspecMsgpackCodec`

Does your function return dataclasses? JSON gives you `dict`s back. The codecs in
[`pashe.contrib.msgspec`][pashe.contrib.msgspec] rebuild your dataclasses, and they're fast.
[`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] stores MessagePack.
It's the smallest and the fastest, and only Python reads it easily.

## `MsgspecJsonCodec`

[`MsgspecJsonCodec`][pashe.contrib.msgspec.MsgspecJsonCodec] rebuilds the same types and stores JSON, for when other
services read the values too, or you do with `redis-cli`.

## `PydanticCodec`

If your function returns pydantic models, or anything a `TypeAdapter` validates, use
[`PydanticCodec`][pashe.contrib.pydantic.PydanticCodec]. You get them back, validated.

## `OrjsonCodec`

If your values are plain JSON data, [`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec] encodes
and decodes them faster.

It reads back the same types as `JsonCodec`, `dict`s and `list`s. So it refuses the same return
types when you decorate the function.

## `PickleCodec`

Some objects no other codec can store. [`PickleCodec`][pashe.codecs.PickleCodec] can. It signs
every value with HMAC under its [`secret`][pashe.codecs.PickleCodec(secret)], so it never unpickles
bytes someone tampered with.

!!! danger "PickleCodec runs code from the backend"

    Unpickling runs whatever code the bytes ask for. `PickleCodec` signs every value and refuses
    one that was tampered with, so keep its secret out of Redis: see
    [Security](../../deep-dive/security.md). It's also the slowest to encode. Use it only for objects
    no other codec can store.

## Custom codec

Need a format none of these writes? Subclass [`Codec`][pashe.codecs.Codec]. Its
[`validate`][pashe.codecs.Codec.validate] refuses a type it can't give back, right when you
decorate the function. Without it, you only find a wrong type when a value is read.

## Comparison

For what each one costs in bytes and microseconds, see
[Benchmarks](../../deep-dive/benchmarks.md#codecs).

!!! tip "The default is the one with no dependency, not the fastest"

    `JsonCodec` needs nothing installed. If your service caches a lot, msgspec is almost four
    times faster to encode and twice as fast to decode. It also gives you your dataclasses back.

## Types

A cached function has the same type as the function it caches. Your type checker sees the same
parameters and the same result. A stored result comes back as its type when the codec can rebuild
it. The default codec, [`JsonCodec`][pashe.codecs.JsonCodec], gives back what JSON holds, so a
`TypedDict` works as it is.

### Return annotation

=== "Sync"

    ```python hl_lines="36"
    --8<-- "caching_functions/types_sync.py"


    --8<-- "caching_functions/types_sync.use"
    ```

=== "Async"

    ```python hl_lines="39"
    --8<-- "caching_functions/types_async.py"


    --8<-- "caching_functions/types_async.use"
    ```

### Decoding

Your function's return annotation tells pashe what type to decode a stored result as. For a batch,
it's the type of the values in the `dict` it returns. The codec does the decoding, so the codec
decides which types come back whole. [Codecs](#types) lists them.

### Types a codec refuses

What if the codec would give your type back as something else? Then pashe refuses it when you
decorate the function, not when it first reads a result. For example, a dataclass under
`JsonCodec` raises [`InvalidOptionsError`][pashe.errors.InvalidOptionsError], and the error names
the codecs that can rebuild it.

A type the codec accepts comes back as it went in. So a miss returns the result your function
returned, and a hit returns the same thing.

### Missing annotations

If your function has no return annotation, or part of
its type is `Any`, a hit gets whatever the codec reads on its own: for example, a list instead of a
tuple under `JsonCodec`.

### Type changes

An entry remembers the shape of its type: its classes, their fields and the fields' types. Say a
deploy adds a field or renames a class. The old entries then become misses, so a process never
decodes an entry into the wrong shape. During a rolling deploy, old and new processes each treat
the other's entries as misses and load. See [Core concepts](../../concepts.md#types) and
[Codecs](#types).
