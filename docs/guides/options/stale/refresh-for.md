# refresh_for

[`refresh_for`][pashe.options.Stale(refresh_for)] is how long a refresh in the background may take,
60 seconds by default.

!!! abstract "API Reference"

    [`refresh_for`][pashe.options.Stale(refresh_for)]

Past it:

1. On the async side the refresh is cancelled and goes to `on_error`, and the result stays stale.
   A thread can't be interrupted, so the sync side lets it run out.
2. Another process may refresh the key, should the one that did have died.

Give a slow function a longer `refresh_for`.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "options/refresh_for_sync.py"


    --8<-- "options/refresh_for_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "options/refresh_for_async.py"


    --8<-- "options/refresh_for_async.use"
    ```
