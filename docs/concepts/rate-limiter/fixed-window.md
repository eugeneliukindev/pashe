# FixedWindow

A client that goes over a limit is back as soon as its window ends, and can go over again.
[`FixedWindow`][pashe.limits.FixedWindow] bans a client that goes over.

## Basic usage

Give the limit a `ban_for`:

=== "Sync"

    ```python hl_lines="8 27-28 32"
    --8<-- "locks_and_rate_limits/fixed_window_sync.py"

    --8<-- "locks_and_rate_limits/fixed_window_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 31 36"
    --8<-- "locks_and_rate_limits/fixed_window_async.py"

    --8<-- "locks_and_rate_limits/fixed_window_async.use"
    ```

## How it works

`calls` calls pass per window, and the window starts with the first call. The first call over the limit blocks the key
for `ban_for`:

```text title="Timeline"
time      process 1             process 2                          limiter
              |                     |                                 |
0 s           |-------------- log_in("ada@example.com") ------------->|
1 s           |-------------- log_in("ada@example.com") ------------->|
2 s           |                     |--- log_in("ada@example.com") -->|
3 s           |                     |--- log_in("ada@example.com") -->|
              |                     |<------- RateLimitedError -------|
              |                     |                                 |
60 s      ========================== per=60 ends ==========================
              |                     |                                 |
61 s          |-------------- log_in("ada@example.com") ------------->|
              |<-------------- RateLimitedError, banned --------------|
              |                     |                                 |
303 s     ======================= ban_for=300 ends ========================
              |                     |                                 |
304 s         |-------------- log_in("ada@example.com") ------------->|
```

## Parameters

### `calls`

[`calls`][pashe.limits.FixedWindow(calls)] is how many calls pass.

### `per`

[`per`][pashe.limits.FixedWindow(per)] is the seconds of a window. `per_second`, `per_minute` and `per_hour` set it for
you: `FixedWindow.per_minute(5, ban_for=300)`.

### `ban_for`

[`ban_for`][pashe.limits.FixedWindow(ban_for)] is how long a client over the limit is refused:
as long as the window by default.
