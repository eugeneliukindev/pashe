# MsgspecJSONCodec

[`MsgspecJSONCodec`][pashe.contrib.msgspec.MsgspecJSONCodec] stores JSON, for when other services read the values
too, or you do with `redis-cli`. It rebuilds the types [`MsgspecMsgpackCodec`](msgspec-msgpack.md) does.

!!! note ""

    Needs the [`msgspec` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

=== "Sync"

    ```python hl_lines="7 29"
    --8<-- "codecs/msgspec_json_sync.py"

    --8<-- "codecs/msgspec_json_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 32"
    --8<-- "codecs/msgspec_json_async.py"

    --8<-- "codecs/msgspec_json_async.use"
    ```

## Parameters

### `enc_hook`

[`enc_hook`][pashe.contrib.msgspec.MsgspecJSONCodec(enc_hook)] is the `enc_hook` of msgspec, given to it as it is:
see [Extending](https://msgspec.dev/extending) in its docs.

### `dec_hook`

[`dec_hook`][pashe.contrib.msgspec.MsgspecJSONCodec(dec_hook)] is the `dec_hook` of msgspec, as well.

What pashe adds is a check of the pair, on the first result: one that comes back different, as from hooks that don't
mirror each other, isn't stored, and `on_error` gets a `CodecError`.
