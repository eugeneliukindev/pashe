# MsgspecMsgpackCodec

[`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] stores MessagePack.
It's the smallest and the fastest, and only Python reads it easily.

!!! note ""

    Needs the [`msgspec` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

Does your function return dataclasses? `JSONCodec` refuses them: JSON gives `dict`s back. This one rebuilds them.

=== "Sync"

    ```python hl_lines="7 29 38"
    --8<-- "codecs/msgspec_sync.py"

    --8<-- "codecs/msgspec_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 32 41"
    --8<-- "codecs/msgspec_async.py"

    --8<-- "codecs/msgspec_async.use"
    ```

## Parameters

### `enc_hook`

[`enc_hook`][pashe.contrib.msgspec.MsgspecMsgpackCodec(enc_hook)] is the `enc_hook` of msgspec, given to it as it is:
see [Extending](https://msgspec.dev/extending) in its docs.

### `dec_hook`

[`dec_hook`][pashe.contrib.msgspec.MsgspecMsgpackCodec(dec_hook)] is the `dec_hook` of msgspec, as well.

What pashe adds is a check of the pair, on the first result: one that comes back different, as from hooks that don't
mirror each other, isn't stored, and `on_error` gets a `CodecError`.
