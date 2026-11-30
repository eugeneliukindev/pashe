# share_loads

When several calls in one process miss the same key at the same time, they share one load. The
first call loads, and the others wait for it and get its result. This is on by default. Set
[`share_loads`][pashe.options.Stampede(share_loads)] to `False` to turn it off.

!!! abstract "API Reference"

    [`share_loads`][pashe.options.Stampede(share_loads)]

=== "Sync"

    ```python hl_lines="32 39"
    --8<-- "stampedes/share_loads_sync.py"


    --8<-- "stampedes/share_loads_sync.use"
    ```

=== "Async"

    ```python hl_lines="35 42"
    --8<-- "stampedes/share_loads_async.py"


    --8<-- "stampedes/share_loads_async.use"
    ```

```text title="Who is asked"
call 1 ---+
call 2 ---+---> cache ---> database    one query, 40 for all three
call 3 ---+
```

## Shared objects

Everyone who waited for the same load gets the same object. Copy a result before you change
it. If your callers change what the function returns, turn `share_loads` off for it.
