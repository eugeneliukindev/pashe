# ttl

What knows how long a value is fresh decides where you give the time.

!!! abstract "API Reference"

    [`ttl`][pashe.Cache.values(ttl)]

| What knows the time | Give it |
| --- | --- |
| it's the same for each value | [`values(..., ttl=600)`][pashe.Cache.values(ttl)] |
| the value itself, such as a token | `values(..., ttl=lambda token: token.expires_in - 60)` |
| only the code that writes, such as "remember me" | `set(key, value, ttl=...)` |

Take the first that fits: a time given with each call is a time spread over your code. `set`,
`set_many`, `add` and `touch` take it, and refuse what `values(...)` refuses, such as `0` with no
window of `Stale`.

=== "Sync"

    ```python hl_lines="9"
    --8<-- "values/ttl_sync.py"


    --8<-- "values/ttl_sync.use"
    ```

=== "Async"

    ```python hl_lines="9"
    --8<-- "values/ttl_async.py"


    --8<-- "values/ttl_async.use"
    ```
