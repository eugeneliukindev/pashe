# SlidingWindow

```python
from pashe.ratelimit import SlidingWindow
```

[`SlidingWindow`][pashe.ratelimit.SlidingWindow] limits the calls in any span of time.

Needs: a [`RateLimiter`](index.md).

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

## Parameters

| Name | What it is |
| --- | --- |
| [`calls`][pashe.ratelimit.SlidingWindow(calls)] | how many calls pass |
| [`per`][pashe.ratelimit.SlidingWindow(per)] | in how many seconds |
