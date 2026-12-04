# Recommended setup

Here's what to install and configure for the common cases. The numbers behind these choices are
on the [codecs](cache/codecs/index.md#choosing-a-codec) and [compressors](cache/compressors/index.md#comparison)
pages.

## Setups to copy

=== "Python services only"

    ```sh
    uv add "pashe[redis,msgspec,zstd]"
    ```

    === "Sync"

        ```python hl_lines="3-7 9-15"
        --8<-- "recommended_setup/msgpack_sync.py"
        ```

    === "Async"

        ```python hl_lines="3-7 9-15"
        --8<-- "recommended_setup/msgpack_async.py"
        ```

=== "Values read by other services"

    ```sh
    uv add "pashe[redis,msgspec]"
    ```

    === "Sync"

        ```python hl_lines="3-6 8-13"
        --8<-- "recommended_setup/json_sync.py"
        ```

    === "Async"

        ```python hl_lines="3-6 8-13"
        --8<-- "recommended_setup/json_async.py"
        ```

=== "pydantic models"

    ```sh
    uv add "pashe[redis,pydantic]"
    ```

    === "Sync"

        ```python hl_lines="3-6 8-13"
        --8<-- "recommended_setup/pydantic_sync.py"
        ```

    === "Async"

        ```python hl_lines="3-6 8-13"
        --8<-- "recommended_setup/pydantic_async.py"
        ```

## Extras to install

| Extra | Take it when | Recommendation |
| --- | --- | --- |
| `redis` | more than one process serves the same data | :material-star:{ .recommended } production backend; Valkey, Dragonfly, KeyDB and Garnet work too |
| `msgspec` | your functions return dataclasses, `TypedDict`s or `msgspec.Struct`s | :material-star:{ .recommended } the default codec of a typed codebase |
| `zstd` | cached values are kilobytes, such as lists and pages | :material-star:{ .recommended } built into Python 3.14; a backport for earlier versions |
| `pydantic` | your functions return pydantic models | only for those: it's the slowest codec that rebuilds types |
| `orjson` | your functions return plain `dict`s and `list`s | the fastest for them, but it doesn't rebuild types |
| `fastapi` | you serve FastAPI | rate limits of routes and their HTTP errors |

## Every other choice

Which backend, near cache and bus should you take? Each page of the User guide ends with its choice, such as
[Choosing a backend](backends/index.md#choosing-a-backend).
