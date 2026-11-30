# FixedWindow

Want a client who goes over to wait longer? With [`FixedWindow`][pashe.ratelimit.FixedWindow],
`calls` calls pass per window, and the window starts with the first call. The first call over the
limit blocks the key for `ban_for`. If you don't set `ban_for`, the ban lasts as long as the
window.

!!! abstract "API Reference"

    [`FixedWindow`][pashe.ratelimit.FixedWindow]

`per_second`, `per_minute` and `per_hour` set `per` for you: `FixedWindow.per_minute(5, ban_for=300)`.

=== "Sync"

    ```python hl_lines="27 32"
    --8<-- "locks_and_rate_limits/fixed_window_sync.py"


    --8<-- "locks_and_rate_limits/fixed_window_sync.use"
    ```

=== "Async"

    ```python hl_lines="31 36"
    --8<-- "locks_and_rate_limits/fixed_window_async.py"


    --8<-- "locks_and_rate_limits/fixed_window_async.use"
    ```
