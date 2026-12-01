# PydanticCodec

- API: [`PydanticCodec`][pashe.contrib.pydantic.PydanticCodec]
  { .pashe-api }

If your function returns pydantic models, or anything a `TypeAdapter` validates, use
`PydanticCodec`. You get them back, validated.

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
