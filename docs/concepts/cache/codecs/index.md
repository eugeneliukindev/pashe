# pashe.codecs

```python
from pashe.codecs import Codec, JsonCodec, PickleCodec
```

A backend stores bytes, so every value your cache keeps has to turn into bytes and back. That's a
codec's job. The return annotation of a cached function tells the codec which type to rebuild.

You give a codec to a cache as its [`codec`][pashe.Cache(codec)], and every value that cache stores goes through it.

## Which codec to take

| Codec | Your functions return | Rebuilds the type | Stored as |
| --- | --- | --- | --- |
| [`JsonCodec`](#jsoncodec), the default | what JSON holds: `dict`s, `list`s, `TypedDict`s | no | JSON |
| [`MsgspecMsgpackCodec`](../../../integrations/msgspec.md#msgspecmsgpackcodec) | dataclasses, `TypedDict`s, `msgspec.Struct`s | yes | MessagePack |
| [`MsgspecJsonCodec`](../../../integrations/msgspec.md#msgspecjsoncodec) | the same, and other services read the values | yes | JSON |
| [`PydanticCodec`](../../../integrations/pydantic.md) | pydantic models, anything a `TypeAdapter` takes | yes | JSON |
| [`OrjsonCodec`](../../../integrations/orjson.md) | what JSON holds, and a lot of it | no | JSON |
| [`PickleCodec`](#picklecodec) | any object, read by Python alone | yes | signed pickle |
| [your own](#codec) | a format none of these writes | as you write it | as you write it |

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

[`JsonCodec`][pashe.codecs.JsonCodec] is the codec of a cache you give none.
A cache has to work with nothing extra installed. It stores what JSON
can hold.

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

### Refused types

`JsonCodec` and `OrjsonCodec` read every value back as `dict`, `list`, `str`, numbers, `bool`
or `None`, and every `dict` key as `str`. Say your function returns another type anywhere
inside: a dataclass, a pydantic model, a `tuple`, a `set`, a `list[User]`, a `User | None` or
a `dict[int, str]`. Then the decorator raises `InvalidOptionsError` when your app starts,
because the results wouldn't be the type the function promises. Give that cache
`MsgspecJsonCodec` or `PydanticCodec`: they rebuild the type.

## `PickleCodec`

[`PickleCodec`][pashe.codecs.PickleCodec] stores any object of Python.
It signs
every value with HMAC under its [`secret`][pashe.codecs.PickleCodec(secret)], so it never unpickles
bytes someone tampered with.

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

!!! danger "PickleCodec runs code from the backend"

    Unpickling runs whatever code the bytes ask for. `PickleCodec` signs every value and refuses
    one that was tampered with, so keep its secret out of Redis: see
    [Security](../../../deep-dive/security.md). It's also the slowest to encode. Use it only for objects
    no other codec can store.

## `Codec`

[`Codec`][pashe.codecs.Codec] is the base class of a codec of your own.
Need a format none of these writes? Subclass it. Its
[`validate`][pashe.codecs.Codec.validate] refuses a type it can't give back, right when you
decorate the function. Without it, you only find a wrong type when a value is read.

=== "Sync"

    ```python hl_lines="49"
    --8<-- "codecs/custom_sync.py"

    --8<-- "codecs/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="52"
    --8<-- "codecs/custom_async.py"

    --8<-- "codecs/custom_async.use"
    ```

## Comparison

For what each one costs in bytes and microseconds, see
[Benchmarks](../../../deep-dive/benchmarks.md#codecs).

!!! tip "The default is the one with no dependency, not the fastest"

    `JsonCodec` needs nothing installed. If your service caches a lot, msgspec is almost four
    times faster to encode and twice as fast to decode. It also gives you your dataclasses back.
