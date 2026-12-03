# First cache

In two minutes you'll see a function answered from a cache. You need [pashe installed](installation.md), and no server.

## Cache a function

Save this as `users.py`. The cache stores its results in memory for now:

=== "Sync"

    ```python hl_lines="30"
    --8<-- "getting_started/function_sync.py"

    --8<-- "getting_started/function_sync.use"
    ```

=== "Async"

    ```python hl_lines="33"
    --8<-- "getting_started/function_async.py"

    --8<-- "getting_started/function_async.use"
    ```

The imports and the database are folded: the plus opens them, and the copy button takes the whole file. Run it, for
async code in `python -m asyncio` after `pip install aiosqlite`.

The last lines call the function: `assert` tells what a call returns, and the comment what it did. The first
found nothing in the cache: a `MISS`. It asked the database, and stored the answer. The second found it there: a
`HIT`, and the database wasn't asked.

!!! check "You should see"

    No `AssertionError`: both calls returned Ada, and the database was asked once.

1. `ttl=300` keeps a result fresh for 5 minutes.
2. `key` names the entry: `get_user(1)` is under `user:1`.
3. The return annotation tells pashe what a stored result comes back as.

## Keep it fresh

Your data changes, and the cache doesn't know. Let's tell it: tag the results, and invalidate the tag when you write.

=== "Sync"

    ```python hl_lines="34 41"
    --8<-- "getting_started/fresh_sync.py"

    --8<-- "getting_started/fresh_sync.use"
    ```

=== "Async"

    ```python hl_lines="37 44"
    --8<-- "getting_started/fresh_async.py"

    --8<-- "getting_started/fresh_async.use"
    ```

`invalidate_tags` makes every result with the tag a miss, so the next call loads the new name.

## Share it between processes

Memory belongs to one process. Over Redis, every process of your service shares the results. Start one; the backend
needs [the `redis` extra](installation.md#backends-and-buses):

```sh
docker run --rm -d -p 6379:6379 redis:8
```

Then change the cache, and nothing else. Open two terminals, process 1 and process 2:

=== "Sync"

    ```python hl_lines="36 43"
    --8<-- "getting_started/cache_sync.py"

    --8<-- "getting_started/cache_sync.use"
    ```

=== "Async"

    ```python hl_lines="40 47"
    --8<-- "getting_started/cache_async.py"

    --8<-- "getting_started/cache_async.use"
    ```

Process 2 was answered from what process 1 stored. And when it renamed the user, process 1 asked the database again.

## Open and close it

A cache connects on its first call, as a client of httpx does, so the examples so far open nothing. Close it when your
application stops: it waits for its refreshes in the background, then closes its backend and its fallback, each one even
if the other fails to close. A closed cache refuses every call with `ClosedError`, and opens no more.

Use the cache as a context manager. It opens as the block begins, so a server that is down shows as the application
starts, not at its first request, and a near cache subscribes to its bus then. It closes as the block ends, an error
included. In a script, use a `with` block. In an application, use it in its lifespan, as here with FastAPI:

=== "Sync"

    ```python hl_lines="13 19"
    --8<-- "getting_started/close_sync.py"
    ```

=== "Async"

    ```python hl_lines="13 19"
    --8<-- "getting_started/close_async.py"
    ```

A `with` block is the same as `cache.open()` at its start and `cache.close()` at its end; `async with` is
`await cache.open()` and `await cache.close()`. Call them yourself where a block doesn't fit. Locks and a rate limiter
open and close the same way, and leave their backend open: it belongs to whoever made it.

Serving with workers, such as gunicorn? Call the cache in the workers alone: see [Workers and fork](production/workers.md).

## Recap

- `@cache(ttl=..., key=...)` keeps the result of a function, and its return annotation brings back its type.
- `tags` and `invalidate_tags` invalidate a result when your data changes.
- Over Redis, every process shares the results; only the line that makes the cache changes.
- A `with` block, or the lifespan of your app, opens and closes the cache.

## Next

Read [How it works](concepts.md) for the whole picture in a few minutes, then build something in
the [tutorial](tutorial.md). After that the guides go in the order you'll work:

1. [Using a cache](concepts/cache/cached.md): functions, keys, TTLs, writes and tags, batches
   and values.
2. [When the source is slow or fails](concepts/cache/options/index.md): stale results, stampedes, limits of
   loads.
3. [Where entries live](concepts/cache/index.md): backends, codecs, a near cache, a fallback.
4. [Locks and rate limits](concepts/locks.md), [the web](integrations/http-caching/cache-headers.md) and
   [frameworks](integrations/frameworks/django.md).
5. [In production](production/checklist.md): what to set up, what to watch, how to test.
