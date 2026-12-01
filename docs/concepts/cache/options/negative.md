# Negative

```python
from pashe.options import Negative
```

[`Negative`][pashe.options.Negative] keeps "there's no such data" as an answer.

Needs: a function under [`@cache`](../cached.md) or [values](../values.md).

## Basic usage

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

```text title="Timeline"
who        request 1       request 2       request 3
cache      empty           no such user    empty
SQL        SELECT                          SELECT
           no rows                         no rows
result     MISS            NOT_FOUND       MISS
           NotFoundError   NotFoundError   NotFoundError
-----------+---------------+---------------+---------------> s
           0               1               31
```

1. The function returns a user: it's stored for 300 seconds.
2. It raises `UserNotFoundError`: the call raises `NotFoundError`, and that answer is kept for 30 seconds.
3. It raises another error: the call raises it, and nothing is kept.

## Parameters

| Name | What it is |
| --- | --- |
| [`on`][pashe.options.Negative(on)] | the error that means "there's no such data", or a tuple of them |
| [`ttl`][pashe.options.Negative(ttl)] | how long that answer is kept: a short one sees data that appears sooner, a long one spares the source more |

## `NotFoundError`

While a "not found" is kept, the cached function raises
[`NotFoundError`][pashe.errors.NotFoundError]. When the call has loaded right now, your function's
error is its cause.

## Stale results

A stale result never hides a "not found".
