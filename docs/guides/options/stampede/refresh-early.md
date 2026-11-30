# refresh_early

Even a key you read all the time expires, and the calls right after that miss or get a stale
result. With [`refresh_early`][pashe.options.Stampede(refresh_early)], pashe refreshes the
result while it's still fresh. Here, calls in its last 10 seconds get it right away, as a HIT, and
one caller refreshes it in the background.

!!! abstract "API Reference"

    [`refresh_early`][pashe.options.Stampede(refresh_early)]

=== "Sync"

    ```python hl_lines="31"
    --8<-- "stampedes/refresh_early_sync.py"


    --8<-- "stampedes/refresh_early_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "stampedes/refresh_early_async.py"


    --8<-- "stampedes/refresh_early_async.use"
    ```

```text title="Who is asked"
 0 s   MISS   you ---> cache ---> database    40
55 s   HIT    you ---> cache                  40, at once
                       cache ...> database    40, behind your back
61 s   HIT    you ---> cache                  40, the new one
```

## Failures

The refresh holds a lock in the backend, so only one process refreshes a key at a time. If a refresh
fails, the error goes to `on_error`. The old result is still returned until its TTL ends, and
after that `Stale` decides.

If nobody reads the key in those last seconds, it expires as usual. Compare this with
`Stale(while_revalidate=...)`: here no call ever gets a result past its TTL. The price is a load a
little more often.
