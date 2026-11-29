# Caching a function

[`@cache(...)`][pashe.Cache.__call__] caches what your function returns. Use `def` functions with a
`Cache` and `async def` ones with an `AsyncCache`. The first call with some arguments runs the
function and stores its result. Later calls with the same arguments get it from the backend, until
its TTL ends.

=== "Sync"

    ```python
    --8<-- "caching_functions/decorator_sync.py:show"
    ```

=== "Async"

    ```python
    --8<-- "caching_functions/decorator_async.py:show"
    ```

That's the core of pashe. Every other option of `@cache(...)` has its own page, and
[Every option](#every-option) lists them all.

!!! warning "Don't change a result in place"

    When several calls miss the same key at once, they share one load and get the same object.
    So if one caller changes it, the others see the change. Copy a result before you change it.
    See [Sharing a load within a process](../stampedes.md#sharing-a-load-within-a-process).

## Reading and writing a result

=== "Sync"

    ```python
    --8<-- "caching_functions/methods_sync.py:show"
    ```

=== "Async"

    ```python
    --8<-- "caching_functions/methods_async.py:show"
    ```

The methods of a [`CachedFunction`][pashe.CachedFunction] take the same arguments as your
function, so they find the same entry.

!!! warning "Cached methods share one entry across instances"

    You can cache a method too. The default key leaves out `self` and `cls`, so all instances
    share one entry for the same arguments. If the result depends on the instance, put it in the
    template, such as `key="user:{self.id}"`.

## One read per request

A request often asks for the same data in several places: the view, a permission check, a
template. Each call reads the backend, which over Redis is a round trip each. Inside
[`pashe.memo()`][pashe.memo], the first call of a key reads it, and the others in the block take
its answer from memory:

```python
with pashe.memo():  # around one request, such as in a middleware
    user = get_user(1)  # reads the backend
    ...
    user = get_user(1)  # from memory
```

It holds for every cache in the thread or the task of the block. A `set`, `delete` or `refresh`
of a key in the block forgets its answer, and so does any invalidation. Each process and each
block keeps its own, so the memory goes when the block ends.

## Every option

=== "Sync"

    ```python
    --8<-- "caching_functions/decorator_options_sync.py:show"
    ```

=== "Async"

    ```python
    --8<-- "caching_functions/decorator_options_async.py:show"
    ```

Each option has its own page: [`ttl`](ttl.md), [`key`](keys.md), [`tags`](../tags.md),
[`stale`](../stale.md), [`stampede`](../stampedes.md), [`negative`](../negative.md) and
[`store`](../store.md).
