# Token bucket

A window lets its whole limit through at once, then makes a client wait for the next window. An API often wants the
opposite: an even pace over time, with a short burst allowed. [`TokenBucket`][pashe.limits.TokenBucket] does that.

## Basic usage

Give the limiter a `TokenBucket`:

=== "Sync"

    ```python hl_lines="6-8 25 27-28 32"
    --8<-- "locks_and_rate_limits/token_bucket_sync.py"

    --8<-- "locks_and_rate_limits/token_bucket_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 27-29 31-32 36"
    --8<-- "locks_and_rate_limits/token_bucket_async.py"

    --8<-- "locks_and_rate_limits/token_bucket_async.use"
    ```

## How it works

A full bucket holds `burst` tokens. A call takes as many as its `cost`, and the bucket gains one back every
`per / calls` seconds, up to `burst`. A call that finds too few tokens is refused, and
[`RateLimitedError`][pashe.errors.RateLimitedError] tells how long until it has them.

??? info "What the backend stores"

    The backend keeps one number per key: the moment the bucket is full again. A call reads it and moves it later by
    its tokens with a compare-and-set, so two processes never take the same token. A refused call writes nothing, and
    the key expires once the bucket is full.

## Set the pace

[`calls`][pashe.limits.TokenBucket(calls)] is how many calls pass per `per` over time: the pace.
[`per`][pashe.limits.TokenBucket(per)] is the seconds `calls` are counted over. `per_second`, `per_minute` and
`per_hour` set it for you: `TokenBucket.per_minute(60, burst=10)`.

## Let a burst through

[`burst`][pashe.limits.TokenBucket(burst)] is how many calls pass at once with a full bucket; `calls` by default. A
`cost` can't be more than it.
