# Getting started

In two minutes you'll see a function answered from a cache. You need [pashe installed](installation.md), and no server.

## Cache a function

Save this as `users.py`. The cache keeps its results in memory for now:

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

```text title="Timeline"
who        request 1     request 2
cache      empty         Ada
SQL        SELECT
result     MISS Ada      HIT Ada
-----------+-------------+-------------> time
```

The imports and the database are folded: the plus opens them, and the copy button takes the whole file. Run it, for
async code in `python -m asyncio` after `pip install aiosqlite`.

The last lines call the function: `assert` tells what a call returns, and the comment what it did. The first
found nothing in the cache: a `MISS`. It
asked the database, and kept the answer. The second found it there: a `HIT`, and the database wasn't asked.

1. `ttl=300` keeps a result fresh for 5 minutes.
2. `key` names the entry: `get_user(1)` is under `user:1`.
3. The return annotation tells pashe what a stored result comes back as.

## Keep it fresh

Your data changes, and the cache doesn't know. Tag the results, and invalidate the tag when you write:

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

```text title="Timeline"
call       get_user      rename        get_user      get_user
cache      empty         drops Ada     empty         Grace
SQL        SELECT        UPDATE        SELECT
result     MISS Ada                    MISS Grace    HIT Grace
-----------+-------------+-------------+-------------+-------------> time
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

## Close it

Close the cache when your application stops, or use it as a context manager. It closes its
backend and its fallback, and it closes each one even if the other fails to close. In a script,
use a `with` block. In an application, close the cache in its lifespan, as here with FastAPI:

=== "Sync"

    ```python
    --8<-- "getting_started/close_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/close_async.py"
    ```

## Next

Read [Core concepts](concepts.md) for the whole picture in a few minutes, then build something in
the [tutorial](tutorial.md). After that the guides go in the order you'll work:

1. [Using a cache](guides/cache/function.md): functions, keys, TTLs, writes and tags, batches
   and values.
2. [When the source is slow or fails](guides/options/index.md): stale results, stampedes, limits of
   loads.
3. [Where entries live](guides/cache/index.md): backends, codecs, a near cache, a fallback.
4. [Locks and rate limits](guides/locks.md), [the web](guides/http/cache-headers.md) and
   [frameworks](guides/frameworks/wsgi/django.md).
5. [In production](guides/operations/choosing.md): what to choose, what to watch, how to test.
