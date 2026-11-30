# PydanticCodec

If your function returns pydantic models, or anything a `TypeAdapter` validates, use
[`PydanticCodec`][pashe.contrib.pydantic.PydanticCodec]. You get them back, validated.

!!! abstract "API Reference"

    [`PydanticCodec`][pashe.contrib.pydantic.PydanticCodec]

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
