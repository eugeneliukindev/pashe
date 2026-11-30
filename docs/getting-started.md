# Getting started

In five minutes you'll have a cache, a cached function, and a way to drop its results.

## Install

```sh
pip install "pashe[redis]"
```

pashe needs Python 3.12 or later, and the `redis` extra brings the Redis backend.
[Installation](installation.md) lists every extra, such as those for pydantic, FastAPI and Django.

## A cache

A cache stores its entries in a backend. In production that's Redis, which every process
shares. In tests, or in a single process, memory works too:

=== "Sync"

    ```python
    --8<-- "getting_started/cache_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/cache_async.py"
    ```

!!! warning "redis-py before 8: pass `socket_timeout`"

    Before version 8, a redis-py client waits forever, and the backend refuses it. Create it as
    `Redis.from_url(url, socket_timeout=1)`: see [Redis and Valkey](guides/setup/backends/redis.md).

`prefix` goes in front of every key, so several services can share one Redis.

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

## A cached function

Decorate a function with the cache. Its arguments make the key, and its return annotation tells
pashe what type the stored result decodes to:

=== "Sync"

    ```python hl_lines="11"
    --8<-- "getting_started/function_sync.py"
    ```

=== "Async"

    ```python hl_lines="11"
    --8<-- "getting_started/function_async.py"
    ```

The result lives in Redis under the prefix and the key, until its TTL ends:

```console title="What the cache keeps in Redis"
$ redis-cli KEYS 'app:*'
1) "app:user:1"
$ redis-cli TTL app:user:1
(integer) 300
```

The first `get_user(1)` runs the function and stores what it returned. The second one finds it
stored, and the function doesn't run.

The other lines of `main` write and drop the stored result: `refresh` loads it again, `set` stores
one you have, `delete` removes it. They take the arguments of the function, as a call does.

## Keep it fresh

Your data changes at the source, and the cache doesn't know. Tag the results, and invalidate the
tag when you write:

=== "Sync"

    ```python
    --8<-- "getting_started/fresh_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/fresh_async.py"
    ```

`invalidate_tags` makes every result with the tag a miss, so the next call loads the new name.
[Writing and dropping a result](guides/caching/writing.md) compares it with `delete`.

## Next

Read [Core concepts](concepts.md) for the whole picture in a few minutes, then build something in
the [tutorial](examples.md). After that the guides go in the order you'll work:

1. [Using a cache](guides/caching/decorator.md): functions, keys, TTLs, writes and tags, batches
   and values.
2. [When the source is slow or fails](guides/options/index.md): stale results, stampedes, limits of
   loads.
3. [Where entries live](guides/setup/cache.md): backends, codecs, a near cache, a fallback.
4. [Locks and rate limits](guides/locks.md), [the web](guides/web/headers.md) and
   [frameworks](guides/integrations/django.md).
5. [In production](guides/choosing.md): what to choose, what to watch, how to test.
