# if_error

Your source goes down. Without a stale result, the call raises. Within
[`IfError`][pashe.options.IfError], given as [`if_error`][pashe.options.Stale(if_error)], a call that hits one of the
errors [`on`][pashe.options.IfError(on)] names gets the stale result instead, and the
error goes to `on_error`.

!!! abstract "API Reference"

    [`IfError`][pashe.options.IfError]

=== "Sync"

    ```python hl_lines="23"
    --8<-- "staleness/if_error_sync.py"


    --8<-- "staleness/if_error_sync.use"
    ```

=== "Async"

    ```python hl_lines="23"
    --8<-- "staleness/if_error_async.py"


    --8<-- "staleness/if_error_async.use"
    ```

```text title="Who is asked"
  0 s   MISS    you ---> cache ---> partner    0.92
120 s   STALE   you ---> cache --x  partner    0.92, the old one, no error
720 s   error   you ---> cache --x  partner    ConnectionError
```

## `stale_for`

[`stale_for`][pashe.options.IfError(stale_for)] is how long past its TTL a result answers the errors.

## `on`

[`on`][pashe.options.IfError(on)] names the error a stale result stands for, or a tuple of them. Any other error
reaches the caller.

!!! warning "Name the errors of your source"

    By default `on` covers every `Exception`, so a stale result would hide your own bugs
    too. Name your source's errors, like `ConnectionError` above.

## Batches

When a [batch](../../cache/batch.md) function raises, the items are one call:

1. If every item the function loads has a stale result within `if_error`, the call gets them.
2. If even one item has none, the call raises.

=== "Sync"

    ```python hl_lines="23"
    --8<-- "caching_functions/batches_if_error_sync.py"


    --8<-- "caching_functions/batches_if_error_sync.use"
    ```

=== "Async"

    ```python hl_lines="23"
    --8<-- "caching_functions/batches_if_error_async.py"


    --8<-- "caching_functions/batches_if_error_async.use"
    ```

A batch waits for its load and never loads in the background. So it refuses `while_revalidate` and
`if_slow`.

## Circuit breaker

Decorate the function with a breaker from another library, under the cache. While the breaker
is open, the call gets the stale result for its error, without waiting for the source.
