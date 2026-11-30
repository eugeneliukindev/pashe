# ttl

[`ttl`][pashe.Cache.__call__(ttl)] sets how long a result stays fresh. Give it seconds, a
`timedelta`, or a function of the result.

!!! abstract "API Reference"

    [`Cache.__call__`][pashe.Cache.__call__] -
    [`TTL`][pashe.options.TTL] -
    [`Duration`][pashe.options.Duration]

## Which to take

=== "Seconds"

    The same for every result.

    === "Sync"

        ```python hl_lines="30"
        --8<-- "caching_functions/ttl_sync.py"


        --8<-- "caching_functions/ttl_sync.use"
        ```

    === "Async"

        ```python hl_lines="33"
        --8<-- "caching_functions/ttl_async.py"


        --8<-- "caching_functions/ttl_async.use"
        ```

=== "A function of the result"

    The result says how long it is valid.

    === "Sync"

        ```python hl_lines="22"
        --8<-- "caching_functions/ttl_from_result_sync.py"


        --8<-- "caching_functions/ttl_from_result_sync.use"
        ```

    === "Async"

        ```python hl_lines="22"
        --8<-- "caching_functions/ttl_from_result_async.py"


        --8<-- "caching_functions/ttl_from_result_async.use"
        ```

## Seconds

A result is fresh for `ttl`, and calls in that time get it from the cache. The first call after
that loads it again and stores the new result.

## Function of the result

Sometimes the result itself says how long it's valid, as a token does. Then give `ttl` a function
of the result:

### Negative TTL

If your function gives a result a negative TTL, pashe doesn't store it, and the error goes to
`on_error`. To leave a result out on purpose, use
[`Store(when=...)`](../options/store/when.md).
