# SlidingWindow

[`SlidingWindow`][pashe.limits.SlidingWindow] limits the calls in any span of time.

| | |
| --- | --- |
| Import | `from pashe.limits import SlidingWindow` |
| Needs | a [`RateLimiter`](index.md) |

## Basic usage

About `calls` calls pass in any span of
`per` seconds, even across the boundary between two windows.

Refused calls aren't counted. So a client that keeps calling over the limit gets through again as
soon as the span has room.

`per_second`, `per_minute` and `per_hour` set `per` for you: `SlidingWindow.per_minute(100)`.

=== "Sync"

    ```python hl_lines="27 32"
    --8<-- "locks_and_rate_limits/sliding_window_sync.py"

    --8<-- "locks_and_rate_limits/sliding_window_sync.use"
    ```

=== "Async"

    ```python hl_lines="31 36"
    --8<-- "locks_and_rate_limits/sliding_window_async.py"

    --8<-- "locks_and_rate_limits/sliding_window_async.use"
    ```

```text title="Timeline"
time      process 1             process 2                          limiter
              |                     |                                 |
0 s           |---------------- search("ada", "pot") ---------------->|
1 s           |---------------- search("ada", "lamp") --------------->|
2 s           |                     |---- search("ada", "kettle") --->|
3 s           |                     |----- search("ada", "pot") ----->|
              |                     |<------- RateLimitedError -------|
              |                     |                                 |
80 s      ============== the first calls are out of the span ==============
              |                     |                                 |
81 s          |                     |----- search("ada", "pot") ----->|
              |                     |<----------- through ------------|
```

## Parameters

### `calls`

[`calls`][pashe.limits.SlidingWindow(calls)] is how many calls pass.

### `per`

[`per`][pashe.limits.SlidingWindow(per)] is the seconds of the span.
