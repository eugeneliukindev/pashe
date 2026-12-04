# Not found

Without a cache, every request for a user that doesn't exist asks the source again, and gets the same answer.
[`NotFound`][pashe.options.NotFound] stores "there's no such data" as an answer.

Give it to `Cache(...)` for every function of the cache, or to `@cache(...)` for one: see
[where each option goes](index.md#where-each-option-goes).

## Basic usage

Someone asks for user 404, and there's no such user. Let's cache that "not found":

=== "Sync"

    ```python hl_lines="4-6 23 30 34"
    --8<-- "staleness/not_found_sync.py"

    --8<-- "staleness/not_found_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 26 33"
    --8<-- "staleness/not_found_async.py"

    --8<-- "staleness/not_found_async.use"
    ```

## How it works

=== "with NotFound(30, on=UserNotFoundError)"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_name(404)
        cache->>db: SELECT
        db-->>cache: no rows
        cache-->>code: NotFoundError
        code->>cache: 1 s, get_name(404)
        cache-->>code: NotFoundError
        Note over code,db: 30 s, NotFound.ttl=30 ends
        code->>cache: 31 s, get_name(404)
        cache->>db: SELECT
        db-->>cache: no rows
        cache-->>code: NotFoundError
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_name(404)
        cache->>db: SELECT
        db-->>cache: no rows
        cache-->>code: UserNotFoundError
        code->>cache: 1 s, get_name(404)
        cache->>db: SELECT
        db-->>cache: no rows
        cache-->>code: UserNotFoundError
        code->>cache: 31 s, get_name(404)
        cache->>db: SELECT
        db-->>cache: no rows
        cache-->>code: UserNotFoundError
    ```

1. The function returns a user: it's stored for 300 seconds.
2. It raises `UserNotFoundError`: the call raises `NotFoundError`, and that answer is kept for 30 seconds.
3. It raises another error: the call raises it, and nothing is stored.

## Set how long it is kept

[`ttl`][pashe.options.NotFound(ttl)] is how long that answer is kept. A short one sees data that appears
sooner, a long one spares the source more.

## Name the error that means not found

[`on`][pashe.options.NotFound(on)] is the error that means "there's no such data", or a tuple of them.

## What a call raises

While a "not found" is kept, the cached function raises
[`NotFoundError`][pashe.errors.NotFoundError]. When the call has loaded right now, your function's
error is its cause.

## Stale results

!!! note

    A stale result never hides a "not found".
