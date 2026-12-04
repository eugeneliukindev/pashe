# JSON

```python
from pashe.codecs import JSONCodec
```

[`JSONCodec`][pashe.codecs.JSONCodec] is the codec of a cache you give none.

## Basic usage

A cache has to work with nothing extra installed. It stores what JSON
can hold.

=== "Sync"

    ```python hl_lines="4-5 27 30"
    --8<-- "codecs/json_sync.py"

    --8<-- "codecs/json_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-7 30 33"
    --8<-- "codecs/json_async.py"

    --8<-- "codecs/json_async.use"
    ```

## Refused types

`JSONCodec` reads every value back as `dict`, `list`, `str`, numbers, `bool` or `None`, and every `dict` key as `str`.
A return type with another type anywhere inside, such as a dataclass, a `tuple`, a `list[User]` or a `dict[int, str]`,
is [refused when you decorate](types.md#types-a-codec-refuses). Give that cache `MsgspecJSONCodec` or `PydanticCodec`:
they rebuild the type.

!!! failure "Don't: return a dataclass under the default JSONCodec"

    ```python hl_lines="3-4 13 16"
    --8<-- "mistakes/json_dataclass_wrong.py"

    --8<-- "mistakes/json_dataclass_wrong.use"
    ```

    It fails as the function is decorated, when your app starts, not at the first hit:

    ```text
    InvalidOptionsError: JSONCodec reads User back as another type: return dict, list, str, numbers, bool or None, or give the cache MsgspecJSONCodec or PydanticCodec, which rebuild it
    ```

!!! success "Do: give the cache a codec that rebuilds it"

    ```python hl_lines="3-5 14"
    --8<-- "mistakes/json_dataclass_right.py"

    --8<-- "mistakes/json_dataclass_right.use"
    ```
