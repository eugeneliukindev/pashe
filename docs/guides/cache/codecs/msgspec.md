# msgspec

The codecs in [`pashe.contrib.msgspec`][pashe.contrib.msgspec], from the `msgspec` extra, rebuild your dataclasses, and
they're fast.

!!! abstract "API Reference"

    [`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] -
    [`MsgspecJsonCodec`][pashe.contrib.msgspec.MsgspecJsonCodec]

Does your function return dataclasses? `JsonCodec` refuses them: JSON gives `dict`s back.

## `MsgspecMsgpackCodec`

[`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] stores MessagePack.
It's the smallest and the fastest, and only Python reads it easily.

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

## `MsgspecJsonCodec`

[`MsgspecJsonCodec`][pashe.contrib.msgspec.MsgspecJsonCodec] rebuilds the same types and stores JSON, for when other
services read the values too, or you do with `redis-cli`.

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
