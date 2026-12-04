# Build a report once

A report takes seconds to build, and everyone opens the dashboard at the same time.

## One build for everyone

One process builds it, the others wait and take its result. Once there is an old report, nobody waits:

=== "Sync"

    ```python hl_lines="7-9 31 34 37-39"
    --8<-- "shop/report_sync.py"

    --8<-- "shop/report_sync.use"
    ```

=== "Async"

    ```python hl_lines="8-10 33-35 38 41-43"
    --8<-- "shop/report_async.py"

    --8<-- "shop/report_async.use"
    ```

## What happens

1. The first call takes the lock, and builds the report.
2. Calls meanwhile, in every process, wait and get the same report.
3. After a minute it's stale: for 10 minutes more a call gets it at once, and one process builds a new one.

See [Stampede](../concepts/cache/options/stampede.md) and [Stale](../concepts/cache/options/stale.md).
