# Caching a function

[`@cache(...)`][pashe.Cache.__call__] caches what your function returns. Use `def` functions with a
`Cache` and `async def` ones with an `AsyncCache`. The first call with some arguments runs the
function and stores its result. Later calls with the same arguments get it from the backend, until
its TTL ends.

=== "Sync"

    ```python
    --8<-- "caching_functions/decorator_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "caching_functions/decorator_async.py"
    ```

What happened:

1. The arguments made a key, and the backend had no entry under it: a miss.
2. The function ran, and its result was stored for `ttl` seconds.
3. The next call made the same key, found the entry, and the function didn't run: a hit.

That's the core of pashe. Every other option of `@cache(...)` has its own page, and
[Every option](#every-option) lists them all.

!!! warning "Don't change a result in place"

    When several calls miss the same key at once, they share one load and get the same object.
    So if one caller changes it, the others see the change. Copy a result before you change it.
    See [Sharing a load within a process](../options/stampede.md#sharing-a-load-within-a-process).

A cached function keeps its signature and gets methods, such as `get_user.get(1)` and
`get_user.delete(1)`: see [Writing and dropping a result](writing.md).

## A cached method

!!! warning "Cached methods share one entry across instances"

    You can cache a method too. The default key leaves out `self` and `cls`, so all instances
    share one entry for the same arguments. If the result depends on the instance, put it in the
    template, such as `key="user:{self.id}"`.

## Every option

=== "Sync"

    ```python
    --8<-- "caching_functions/decorator_options_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "caching_functions/decorator_options_async.py"
    ```

Each option has its own page: [`ttl`](ttl.md), [`key`](keys.md), [`tags`](../invalidation/tags.md),
[`stale`](../options/stale.md), [`stampede`](../options/stampede.md), [`load`](../options/load.md),
[`store`](../options/store.md) and [`negative`](../options/negative.md).

## Recap

- `@cache(ttl=60)` on a function stores what it returns, by its arguments.
- Every option has a page of its own; a method names its instance in `key=`.
- Next: [Keys](keys.md).
