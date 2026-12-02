# MsgspecMsgpackCodec

[`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] stores MessagePack.
It's the smallest and the fastest, and only Python reads it easily.

| | |
| --- | --- |
| Import | `from pashe.contrib.msgspec import MsgspecMsgpackCodec` |
| Needs | the `msgspec` extra |

## Basic usage

Does your function return dataclasses? `JSONCodec` refuses them: JSON gives `dict`s back. This one rebuilds them.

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

## Parameters

### `enc_hook`

[`enc_hook`][pashe.contrib.msgspec.MsgspecMsgpackCodec(enc_hook)] writes a value msgspec doesn't know as one it
does, such as a `Decimal` as a `str`.

### `dec_hook`

[`dec_hook`][pashe.contrib.msgspec.MsgspecMsgpackCodec(dec_hook)] rebuilds it as the type the result names:

```python
# a Decimal written as a str, and read back
codec = MsgspecMsgpackCodec(enc_hook=str, dec_hook=lambda kind, value: kind(value))
```

A pair of hooks that don't mirror each other shows on the first result: it comes back different, so it isn't stored,
and `on_error` gets a `CodecError`.
