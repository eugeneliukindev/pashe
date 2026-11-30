# get_or_load

Does a miss have a source, but no function to decorate? Say, the key comes from a request, or the
load is a few lines inside a handler. Then call [`get_or_load`][pashe.Values.get_or_load].

!!! abstract "API Reference"

    [`Values.get_or_load`][pashe.Values.get_or_load]

=== "Sync"

    ```python hl_lines="37"
    --8<-- "caching_functions/values_load_sync.py"


    --8<-- "caching_functions/values_load_sync.use"
    ```

=== "Async"

    ```python hl_lines="40"
    --8<-- "caching_functions/values_load_async.py"


    --8<-- "caching_functions/values_load_async.use"
    ```

```text title="Who is asked"
MISS   you ---> cache ---> database    Ada
HIT    you ---> cache                  Ada
       invalidate_tags("user:1")       the tag user:1 is dropped
MISS   you ---> cache ---> database    Ada
```

It does what a call of a cached function does: it answers from the cache, or calls the load and
stores what it returns. It takes the same options: `stale`, `stampede`, `load`, `store` and
`negative`, next to `ttl`. Why make the object once, and not per call? The calls of one `Values`
share their loads, as the calls of one cached function do. Two `Values` share nothing.

!!! tip "Got a function? Cache it instead"

    If a function loads the data, decorate it with `@cache(...)`. It builds the key and the tags
    from its arguments, and type checkers check the arguments.
