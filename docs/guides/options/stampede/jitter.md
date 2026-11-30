# jitter

Entries stored together, say after a deploy or a cold start, also expire together. Then your
source gets all their loads at once. [`jitter`][pashe.options.Stampede(jitter)] gives each entry a
TTL of its own, a little shorter or longer. It applies to the TTL of `Negative` too.

!!! abstract "API Reference"

    [`jitter`][pashe.options.Stampede(jitter)]

With `jitter=0.1` and `ttl=60`, an entry lives between 54 and 66 seconds. Entries stored together
now refresh over 12 seconds instead of all in the same moment.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "stampedes/jitter_sync.py"


    --8<-- "stampedes/jitter_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "stampedes/jitter_async.py"


    --8<-- "stampedes/jitter_async.use"
    ```
