# if_slow

A slow source holds up every call that waits for it. Within
[`IfSlow`][pashe.options.IfSlow], given as [`if_slow`][pashe.options.Stale(if_slow)], once a call has waited
[`after`][pashe.options.IfSlow(after)], it gets the stale result. The load goes on in the
background for the calls after it.

!!! abstract "API Reference"

    [`IfSlow`][pashe.options.IfSlow]

=== "Sync"

    ```python hl_lines="32"
    --8<-- "staleness/if_slow_sync.py"


    --8<-- "staleness/if_slow_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "staleness/if_slow_async.py"


    --8<-- "staleness/if_slow_async.use"
    ```

```text title="Who is asked"
 0 s   MISS    you ---> cache ---> database    40
70 s   STALE   you ---> cache ---> database    40, the old one, after 0.1 s
                        cache ...> database    40, the same query goes on
71 s   HIT     you ---> cache                  40, the new one
```

## `stale_for`

[`stale_for`][pashe.options.IfSlow(stale_for)] is how long past its TTL a result answers slow loads.

## `after`

[`after`][pashe.options.IfSlow(after)] is how long a call waits before it gets the stale result.
