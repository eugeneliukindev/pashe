# JSONCodec

```python
from pashe.codecs import JSONCodec
```

[`JSONCodec`][pashe.codecs.JSONCodec] is the codec of a cache you give none.

## Basic usage

A cache has to work with nothing extra installed. It stores what JSON
can hold.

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

`JSONCodec` and `OrjsonCodec` read every value back as `dict`, `list`, `str`, numbers, `bool`
or `None`, and every `dict` key as `str`. Say your function returns another type anywhere
inside: a dataclass, a pydantic model, a `tuple`, a `set`, a `list[User]`, a `User | None` or
a `dict[int, str]`. Then the decorator raises `InvalidOptionsError` when your app starts,
because the results wouldn't be the type the function promises. Give that cache
`MsgspecJSONCodec` or `PydanticCodec`: they rebuild the type.

!!! failure "Don't: return a dataclass under the default JSONCodec"

    ```python hl_lines="13 16"
    --8<-- "mistakes/json_dataclass_wrong.py"

    --8<-- "mistakes/json_dataclass_wrong.use"
    ```

    It fails as the function is decorated, when your app starts, not at the first hit:

    ```text
    InvalidOptionsError: JSONCodec reads User back as another type: return dict, list, str, numbers, bool or None, or give the cache MsgspecJSONCodec or PydanticCodec, which rebuild it
    ```

!!! success "Do: give the cache a codec that rebuilds it"

    ```python hl_lines="5 14"
    --8<-- "mistakes/json_dataclass_right.py"

    --8<-- "mistakes/json_dataclass_right.use"
    ```
