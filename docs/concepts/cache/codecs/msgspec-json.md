# msgspec JSON

[`MsgspecJSONCodec`][pashe.contrib.msgspec.MsgspecJSONCodec] stores JSON, for when other services read the values
too, or you do with `redis-cli`. It rebuilds the types [`MsgspecMsgpackCodec`](msgspec-msgpack.md) does.

!!! note ""

    Needs the [`msgspec` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

=== "Sync"

    ```python hl_lines="5-7 29"
    --8<-- "codecs/msgspec_json_sync.py"

    --8<-- "codecs/msgspec_json_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32"
    --8<-- "codecs/msgspec_json_async.py"

    --8<-- "codecs/msgspec_json_async.use"
    ```

## Store types msgspec doesn't know

[`enc_hook`][pashe.contrib.msgspec.MsgspecJSONCodec(enc_hook)] and
[`dec_hook`][pashe.contrib.msgspec.MsgspecJSONCodec(dec_hook)] work as those of
[`MsgspecMsgpackCodec`](msgspec-msgpack.md#store-types-msgspec-doesnt-know).
