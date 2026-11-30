# JsonCodec

A cache has to work with nothing extra installed. [`JsonCodec`][pashe.codecs.JsonCodec] stores
what JSON can hold, and a cache uses it when you don't pass `codec=`.

!!! abstract "API Reference"

    [`JsonCodec`][pashe.codecs.JsonCodec]

=== "Sync"

    ```python hl_lines="30"
    --8<-- "codecs/json_sync.py"


    --8<-- "codecs/json_sync.use"
    ```

=== "Async"

    ```python hl_lines="33"
    --8<-- "codecs/json_async.py"


    --8<-- "codecs/json_async.use"
    ```

## Refused types

`JsonCodec` and `OrjsonCodec` read every value back as `dict`, `list`, `str`, numbers, `bool`
or `None`, and every `dict` key as `str`. Say your function returns another type anywhere
inside: a dataclass, a pydantic model, a `tuple`, a `set`, a `list[User]`, a `User | None` or
a `dict[int, str]`. Then the decorator raises `InvalidOptionsError` when your app starts,
because the results wouldn't be the type the function promises. Give that cache
`MsgspecJsonCodec` or `PydanticCodec`: they rebuild the type.
