# Negative

[`Negative`][pashe.options.Negative] keeps "there's no such data" as an answer.
Someone asks for user 7, and there's no user 7. Without a cache, every request for user 7 asks the
source again, and gets the same answer. Let's cache that "not found"
instead.

=== "Sync"

    ```python hl_lines="30"
    --8<-- "staleness/not_found_sync.py"

    --8<-- "staleness/not_found_sync.use"
    ```

=== "Async"

    ```python hl_lines="33"
    --8<-- "staleness/not_found_async.py"

    --8<-- "staleness/not_found_async.use"
    ```

```text title="Who is asked"
 0 s   MISS        you ---> cache ---> database    no such user: kept for 30 s
 1 s   NOT_FOUND   you ---> cache                  no such user
31 s   MISS        you ---> cache ---> database    no such user: kept for 30 s
```

## How it works

### Answers

1. The function returns a user: it's stored for 300 seconds.
2. It raises `UserNotFoundError`: the call raises `NotFoundError`, and that answer is kept for 30 seconds.
3. It raises another error: the call raises it, and nothing is kept.

### `NotFoundError`

While a "not found" is kept, the cached function raises
[`NotFoundError`][pashe.errors.NotFoundError]. When the call has loaded right now, your function's
error is its cause.

### Stale results

A stale result never hides a "not found".

## Parameters

### `on`

The error that means "there's no such data", or a tuple of them, is
[`on`][pashe.options.Negative(on)].

### `ttl`

pashe keeps the answer for [`ttl`][pashe.options.Negative(ttl)]. A short one sees data that appears sooner, a long
one spares the source more.
