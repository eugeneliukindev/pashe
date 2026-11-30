# Negative

Someone asks for user 7, and there's no user 7. Without a cache, every request for user 7 asks the
source again, and gets the same answer. [`Negative`][pashe.options.Negative] caches that "not
found" instead.

## `on` and `ttl`

List the errors that mean "there's no such data" in
[`on`][pashe.options.Negative(on)], and pashe keeps each one for [`ttl`][pashe.options.Negative(ttl)].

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

1. The function returns a user: it's stored for 300 seconds.
2. It raises `UserNotFoundError`: the call raises `NotFoundError`, and that answer is kept for 30 seconds.
3. It raises another error: the call raises it, and nothing is kept.

## `NotFoundError`

While a "not found" is kept, the cached function raises
[`NotFoundError`][pashe.errors.NotFoundError]. When the call has loaded right now, your function's
error is its cause.

## Stale results

A stale result never hides a "not found".
