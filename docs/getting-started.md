# First cache

In two minutes you'll see a function answered from a cache. You need [pashe installed](installation.md), and no server.

## Cache a function

Save this as `users.py`. The cache stores its results in memory for now:

=== "Sync"

    ```python hl_lines="4-5 27 30"
    --8<-- "getting_started/function_sync.py"

    --8<-- "getting_started/function_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-7 30 33"
    --8<-- "getting_started/function_async.py"

    --8<-- "getting_started/function_async.use"
    ```

The last lines call the function: `assert` tells what a call returns, and the comment after it what the call did. Every
example of these docs ends this way. The comment starts with the [status](concepts.md#every-answer-a-call-can-get) of
the call. The first found nothing in the cache: a `MISS`. It asked the database, and stored the answer. The second
found it there: a `HIT`, and the database wasn't asked.

!!! check "You should see"

    No `AssertionError`: both calls returned Ada, and the database was asked once.

1. `ttl=300` keeps a result fresh for 5 minutes.
2. `key` names the entry: `get_user(1)` is under `user:1`.
3. The return annotation tells pashe what a stored result comes back as.

## Open and close it

A cache connects on its first call, as a client of httpx does, so the examples so far open nothing. Close it when your
application stops: it waits for its refreshes in the background, then closes its backend and its fallback, each one even
if the other fails to close. A closed cache refuses every call with `ClosedError`, and opens no more.

Use the cache as a context manager. It opens as the block begins, so a server that is down shows as the application
starts, not at its first request, and a near cache subscribes to its bus then. It closes as the block ends, an error
included. In a script, use a `with` block. In an application, use it in its lifespan, as here with FastAPI:

=== "Sync"

    ```python hl_lines="6-7 9 13 19"
    --8<-- "getting_started/close_sync.py"
    ```

=== "Async"

    ```python hl_lines="6-7 9 13 19"
    --8<-- "getting_started/close_async.py"
    ```

A `with` block is the same as `cache.open()` at its start and `cache.close()` at its end; `async with` is
`await cache.open()` and `await cache.close()`. Call them yourself where a block doesn't fit. Locks and a rate limiter
open and close the same way, and leave their backend open: it belongs to whoever made it.

!!! warning "Serving with workers, such as gunicorn?"

    Open the cache in the workers alone, not before the fork: see [Workers and fork](production/workers.md).

## Recap

- `@cache(ttl=..., key=...)` keeps the result of a function, and its return annotation brings back its type.
- A `with` block, or the lifespan of your app, opens and closes the cache.

Next, the [tutorial](tutorial.md) puts a cache in front of a slow database, one problem at a time: stale results,
an outage, a change of data, many processes over Redis.
