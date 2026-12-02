# MsgspecJSONCodec

[`MsgspecJSONCodec`][pashe.contrib.msgspec.MsgspecJSONCodec] stores JSON, for when other services read the values
too, or you do with `redis-cli`. It rebuilds the types [`MsgspecMsgpackCodec`](msgspec-msgpack.md) does.

| | |
| --- | --- |
| Import | `from pashe.contrib.msgspec import MsgspecJSONCodec` |
| Needs | the `msgspec` extra |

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

## Parameters

### `enc_hook`

[`enc_hook`][pashe.contrib.msgspec.MsgspecJSONCodec(enc_hook)] writes a value msgspec doesn't know as one it
does, such as a `Decimal` as a `str`.

### `dec_hook`

[`dec_hook`][pashe.contrib.msgspec.MsgspecJSONCodec(dec_hook)] rebuilds it as the type the result names:

```python
# a Decimal written as a str, and read back
codec = MsgspecJSONCodec(enc_hook=str, dec_hook=lambda kind, value: kind(value))
```

A pair of hooks that don't mirror each other shows on the first result: it comes back different, so it isn't stored,
and `on_error` gets a `CodecError`.
