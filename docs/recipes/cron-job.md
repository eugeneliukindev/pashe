# Run a job once

Every process starts the nightly job, and only one should run it.

## Lock or skip

`try_lock` takes the lock if it's free, and never waits:

=== "Sync"

    ```python hl_lines="5-6 23 27"
    --8<-- "recipes/cron_job_sync.py"

    --8<-- "recipes/cron_job_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-8 26 30"
    --8<-- "recipes/cron_job_async.py"

    --8<-- "recipes/cron_job_async.use"
    ```

## What happens

1. The first process takes the lock, and runs the job. The lock is extended while it runs.
2. The others get `None`, and skip.
3. If the process dies, the lock frees itself after 10 minutes.

!!! note "The lock doesn't remember"

    A process that starts after the job has ended runs it again: the lock only keeps runs apart.

See [Locks](../concepts/locks.md).
