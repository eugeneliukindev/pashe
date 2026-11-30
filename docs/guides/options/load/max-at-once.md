# max_at_once

Some sources can only handle so many requests at once, such as a database with a pool of ten
connections. [`max_at_once`][pashe.options.Load(max_at_once)] limits how many loads one function
runs at the same time in one process, whatever their keys.

!!! abstract "API Reference"

    [`max_at_once`][pashe.options.Load(max_at_once)]

=== "Sync"

    ```python hl_lines="32"
    --8<-- "stampedes/max_at_once_sync.py"


    --8<-- "stampedes/max_at_once_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "stampedes/max_at_once_async.py"


    --8<-- "stampedes/max_at_once_async.use"
    ```

```text title="Who is asked"
0.0 s   call 1   you ---> cache ---> database    its report, after 0.2 s
0.0 s   call 2   you ---> cache                  waits for call 1
0.2 s   call 2            cache ---> database    its report, after 0.2 s
```

## Over the limit

A call over the limit waits for a free place. If there's a stale result for it, the call returns
that result right away instead, and your hooks get an `OverloadedError`. A batch counts as one
load.

## Processes

The limit is per process: eight workers with `max_at_once=10` send up to 80 loads at once.
