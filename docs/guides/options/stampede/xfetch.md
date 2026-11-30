# XFetch

Which window fits `refresh_early`? It depends on how long the load takes, and you pick it for
each function. Give it [`XFetch`][pashe.options.XFetch] instead of a number, and it picks the
moment for you, as the paper says (Vattani et al., VLDB 2015). Each entry keeps how long its load
took. A call refreshes it in the background with a chance that grows as the TTL comes close, sooner
for a slow load.

!!! abstract "API Reference"

    [`XFetch`][pashe.options.XFetch]

```text
refresh when  now - load_seconds * beta * ln(random())  >=  the end of the TTL
```

A [`beta`][pashe.options.XFetch(beta)] of `1` is the paper's choice, and more refreshes earlier. One of the
calls in the last
moments refreshes, and the processes don't all pick the same moment. A result set by hand took no
load, so it refreshes at the TTL.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "stampedes/xfetch_sync.py"


    --8<-- "stampedes/xfetch_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "stampedes/xfetch_async.py"


    --8<-- "stampedes/xfetch_async.use"
    ```
