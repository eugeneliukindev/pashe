# Fixed window

A client that goes over a limit is back as soon as its window ends, and can go over again.
[`FixedWindow`][pashe.limits.FixedWindow] bans a client that goes over.

## Basic usage

Give the limit a `ban_for`:

=== "Sync"

    ```python hl_lines="6-8 25 27-28 32"
    --8<-- "locks_and_rate_limits/fixed_window_sync.py"

    --8<-- "locks_and_rate_limits/fixed_window_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 27-29 31-32 36"
    --8<-- "locks_and_rate_limits/fixed_window_async.py"

    --8<-- "locks_and_rate_limits/fixed_window_async.use"
    ```

## How it works

`calls` calls pass per window, and the window starts with the first call. The first call over the limit blocks the key
for `ban_for`:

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
    p1->>limiter: log_in("ada@example.com")
    p1->>limiter: 1 s, log_in("ada@example.com")
    p2->>limiter: 2 s, log_in("ada@example.com")
    rect rgba(128, 128, 128, 0.1)
        Note over p1,limiter: the limit is reached, ada is banned
        p2->>limiter: 3 s, log_in("ada@example.com")
        limiter-->>p2: RateLimitedError
        Note over p1,limiter: 60 s, per=60 ends
        p1->>limiter: 61 s, log_in("ada@example.com")
        limiter-->>p1: RateLimitedError, banned
        Note over p1,limiter: 303 s, ban_for=300 ends
    end
    p1->>limiter: 304 s, log_in("ada@example.com")
```

## Set the limit

[`calls`][pashe.limits.FixedWindow(calls)] is how many calls pass. [`per`][pashe.limits.FixedWindow(per)] is the
seconds of a window. `per_second`, `per_minute` and `per_hour` set it for you: `FixedWindow.per_minute(5, ban_for=300)`.

## Set how long a ban lasts

[`ban_for`][pashe.limits.FixedWindow(ban_for)] is how long a client over the limit is refused:
as long as the window by default.
