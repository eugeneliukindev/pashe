# FixedWindow

[`FixedWindow`][pashe.ratelimit.FixedWindow] bans a client that goes over.
Want a client who goes over to wait longer? Here,
`calls` calls pass per window, and the window starts with the first call. The first call over the
limit blocks the key for `ban_for`. If you don't set `ban_for`, the ban lasts as long as the
window.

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

## Parameters

- [`calls`][pashe.ratelimit.FixedWindow(calls)]: how many calls pass.
- [`per`][pashe.ratelimit.FixedWindow(per)]: in how many seconds.
- [`ban_for`][pashe.ratelimit.FixedWindow(ban_for)]: how long a client over the limit is refused; as long as the
  window by default.

## Methods

- [`per_second()`][pashe.ratelimit.FixedWindow.per_second]: a limit of calls in a second.
- [`per_minute()`][pashe.ratelimit.FixedWindow.per_minute]: a limit of calls in a minute.
- [`per_hour()`][pashe.ratelimit.FixedWindow.per_hour]: a limit of calls in an hour.
