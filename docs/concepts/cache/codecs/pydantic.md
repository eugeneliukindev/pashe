# PydanticCodec

[`PydanticCodec`][pashe.contrib.pydantic.PydanticCodec] stores pydantic models.

!!! note ""

    Needs the [`pydantic` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

If your function returns pydantic models, or anything a `TypeAdapter` validates, use
it. You get them back, validated.

=== "Sync"

    ```python hl_lines="8 30 38"
    --8<-- "codecs/pydantic_sync.py"

    --8<-- "codecs/pydantic_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 32 40"
    --8<-- "codecs/pydantic_async.py"

    --8<-- "codecs/pydantic_async.use"
    ```
