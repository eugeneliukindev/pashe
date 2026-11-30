# Cached function

[`@cache(...)`][pashe.Cache.__call__] caches what your function returns. Use `def` functions with a
`Cache` and `async def` ones with an `AsyncCache`. The first call with some arguments runs the
function and stores its result. Later calls with the same arguments get it from the backend, until
its TTL ends.

## `@cache`

=== "Sync"

    ```python hl_lines="30"
    --8<-- "caching_functions/decorator_sync.py"


    --8<-- "caching_functions/decorator_sync.use"
    ```

=== "Async"

    ```python hl_lines="33"
    --8<-- "caching_functions/decorator_async.py"


    --8<-- "caching_functions/decorator_async.use"
    ```

What happened:

1. The arguments made a key, and the backend had no entry under it: a miss.
2. The function ran, and its result was stored for `ttl` seconds.
3. The next call made the same key, found the entry, and the function didn't run: a hit.

!!! warning "Don't change a result in place"

    When several calls miss the same key at once, they share one load and get the same object.
    So if one caller changes it, the others see the change. Copy a result before you change it.
    See [`share_loads`](../options/stampede.md#share_loads).

## Methods

A cached function keeps its signature and gets methods, such as `get_user.get(1)` and
`get_user.delete(1)`: see [get, set, refresh, delete](methods.md).

## Methods of a class

You can cache a method too.

!!! warning "Cached methods share one entry across instances"

    The default key leaves out `self` and `cls`, so all instances share one entry for the same
    arguments. If the result depends on the instance, put it in the template, such as
    `key="user:{self.id}"`.

## Every option

=== "Sync"

    ```python
    --8<-- "caching_functions/decorator_options_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "caching_functions/decorator_options_async.py"
    ```

Each option has its own page: [`ttl`](ttl.md), [`key`](key.md), [`tags`](invalidation/tags.md),
[`stale`](../options/stale.md), [`stampede`](../options/stampede.md), [`load`](../options/load.md),
[`store`](../options/store.md) and [`negative`](../options/negative.md).
