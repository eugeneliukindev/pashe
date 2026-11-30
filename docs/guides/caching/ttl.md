# TTL: how long a result is kept

[`ttl`][pashe.Cache.__call__(ttl)] sets how long a result stays fresh. Give it seconds, a
`timedelta`, or a function of the result.

## How long a result is fresh

A result is fresh for `ttl`, and calls in that time get it from the cache. The first call after
that loads it again and stores the new result.

=== "Sync"

    ```python hl_lines="15"
    --8<-- "caching_functions/ttl_sync.py"
    ```

=== "Async"

    ```python hl_lines="15"
    --8<-- "caching_functions/ttl_async.py"
    ```

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 60" data-start="0"><b>HIT</b><br>fresh, from the cache</div>
<div class="pashe-timeline__source" data-start="60 s"><b>MISS</b><br>the next call loads and stores it again</div>
</div>

## TTL from the result

Sometimes the result itself says how long it's valid, as a token does. Then give `ttl` a function
of the result:

=== "Sync"

    ```python hl_lines="14"
    --8<-- "caching_functions/ttl_from_result_sync.py"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "caching_functions/ttl_from_result_async.py"
    ```

!!! warning "A negative TTL is an error, not a way to skip a result"

    If your function gives a result a negative TTL, pashe doesn't store it, and the error goes to
    `on_error`. To leave a result out on purpose, use
    [`Store(when=...)`](../options/store.md#a-result-that-will-change).

## Recap

- `ttl` is how long a result is fresh: seconds, a `timedelta`, or a function of the result.
- Next: [Types](types.md).
