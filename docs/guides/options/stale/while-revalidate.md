# while_revalidate

Right after the TTL, a call would have to wait for the refresh. Within
[`while_revalidate`][pashe.options.Stale(while_revalidate)], the call gets the stale result right
away, and one caller refreshes it in the background.

!!! abstract "API Reference"

    [`while_revalidate`][pashe.options.Stale(while_revalidate)]

While the window lasts, no caller waits for the source. Want to refresh before the result goes
stale? See [`refresh_early`](../stampede/refresh-early.md).

=== "Sync"

    ```python hl_lines="35"
    --8<-- "staleness/while_revalidate_sync.py"


    --8<-- "staleness/while_revalidate_sync.use"
    ```

=== "Async"

    ```python hl_lines="38"
    --8<-- "staleness/while_revalidate_async.py"


    --8<-- "staleness/while_revalidate_async.use"
    ```

```text title="Who is asked"
 0 s   MISS    you ---> cache ---> database    40
70 s   STALE   you ---> cache                  40, the old one, at once
                        cache ...> database    45, behind your back
71 s   HIT     you ---> cache                  45
```
