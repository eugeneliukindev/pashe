# Warm up after a deploy

The first visitors after a deploy find an empty cache, and wait.

## Load before the traffic

Call `warm_up` when your application starts. A price another process has stored is left alone:

=== "Sync"

    ```python hl_lines="4-5 27 32 41"
    --8<-- "recipes/warm_up_sync.py"

    --8<-- "recipes/warm_up_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-7 30 35 43-44"
    --8<-- "recipes/warm_up_async.py"

    --8<-- "recipes/warm_up_async.use"
    ```

!!! warning "Entries stored together end together"

    Give them [`jitter`](../concepts/cache/options/stampede.md#spread-the-expiries), so they don't all load in one
    moment an hour later.

See [Stampede](../concepts/cache/options/stampede.md).
