# SlidingWindow

A limit per window lets a burst of twice the calls through across the boundary between two windows.
[`SlidingWindow`][pashe.limits.SlidingWindow] limits the calls in any span of time.

## Basic usage

Give the limiter a `SlidingWindow`:

=== "Sync"

    ```python hl_lines="8 27-28 32"
    --8<-- "locks_and_rate_limits/sliding_window_sync.py"

    --8<-- "locks_and_rate_limits/sliding_window_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 31-32 36"
    --8<-- "locks_and_rate_limits/sliding_window_async.py"

    --8<-- "locks_and_rate_limits/sliding_window_async.use"
    ```

## How it works

About `calls` calls pass in any span of `per` seconds, even across the boundary between two windows.

Refused calls aren't counted. So a client that keeps calling over the limit gets through again as soon as the span has
room:

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    box rgba(128, 128, 128, 0.1) process 1
        participant p1 as process 1
    end
    box rgba(128, 128, 128, 0.1) process 2
        participant p2 as process 2
    end
    participant limiter as limiter
    p1->>limiter: search("ada", "pot")
    p1->>limiter: 1 s, search("ada", "lamp")
    p2->>limiter: 2 s, search("ada", "kettle")
    rect rgba(128, 128, 128, 0.1)
        Note over p1,limiter: the limit is reached
        p2->>limiter: 3 s, search("ada", "pot")
        limiter-->>p2: RateLimitedError
    end
    Note over p1,limiter: 80 s, the first calls are out of the span
    p2->>limiter: 81 s, search("ada", "pot")
    limiter-->>p2: through
```

## Parameters

### `calls`

[`calls`][pashe.limits.SlidingWindow(calls)] is how many calls pass.

### `per`

[`per`][pashe.limits.SlidingWindow(per)] is the seconds of the span. `per_second`, `per_minute` and `per_hour` set it
for you: `SlidingWindow.per_minute(100)`.
