# msgspec MessagePack

[`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] stores MessagePack.
It's the smallest and the fastest, and only Python reads it easily.

!!! note ""

    Needs the [`msgspec` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

Your function returns dataclasses? This codec gives them back.

=== "Sync"

    ```python hl_lines="5-7 29 38"
    --8<-- "codecs/msgspec_sync.py"

    --8<-- "codecs/msgspec_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32 41"
    --8<-- "codecs/msgspec_async.py"

    --8<-- "codecs/msgspec_async.use"
    ```

## Store types msgspec doesn't know

[`enc_hook`][pashe.contrib.msgspec.MsgspecMsgpackCodec(enc_hook)] and
[`dec_hook`][pashe.contrib.msgspec.MsgspecMsgpackCodec(dec_hook)] are the hooks of msgspec, given to it as they are:
see [Extending](https://msgspec.dev/extending) in its docs.

!!! warning "The two hooks must mirror each other"

    pashe reads the first result back. One that comes back different isn't stored, and `on_error` gets a `CodecError`:
    see [Types a codec refuses](types.md#types-a-codec-refuses).
