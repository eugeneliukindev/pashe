# Cached function

[`@cache(...)`][pashe.Cache.__call__] caches what your function returns.

## Basic usage

You have a function that asks a database:

=== "Sync"

    ```python
    def get_user(user_id: int) -> dict:
        return fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

=== "Async"

    ```python
    async def get_user(user_id: int) -> dict:
        return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

Decorate it. `ttl` is how long a result stays fresh, and `key` names the entry of a call:

=== "Sync"

    ```python
    @cache(ttl=300, key="user:{user_id}")
    def get_user(user_id: int) -> dict:
        return fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

=== "Async"

    ```python
    @cache(ttl=300, key="user:{user_id}")
    async def get_user(user_id: int) -> dict:
        return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

You call it as before. The first call finds nothing and runs the function: a `MISS`. The next one finds the result: a
`HIT`, and the database isn't asked:

=== "Sync"

    ```python
    assert get_user(1) == {"id": 1, "name": "Ada"}  # MISS: asks the database, keeps it for 300 s
    assert get_user(1) == {"id": 1, "name": "Ada"}  # HIT: from the cache
    assert get_user(2) == {"id": 2, "name": "Bob"}  # MISS: another key
    ```

=== "Async"

    ```python
    assert await get_user(1) == {"id": 1, "name": "Ada"}  # MISS: asks the database, keeps it for 300 s
    assert await get_user(1) == {"id": 1, "name": "Ada"}  # HIT: from the cache
    assert await get_user(2) == {"id": 2, "name": "Bob"}  # MISS: another key
    ```

??? example "The whole example"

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

!!! warning "Don't change a result in place"

    When several calls miss the same key at once, they share one load and get the same object.
    So if one caller changes it, the others see the change. Copy a result before you change it.
    See [`share_loads`](../options/stampede.md#in-one-process).

## Parameters

- [`ttl`][pashe.Cache.__call__(ttl)]: how long a result is fresh. See [ttl](ttl.md).
- [`key`][pashe.Cache.__call__(key)]: names the entry of a call. See [key](key.md).
- [`tags`][pashe.Cache.__call__(tags)]: what drops the result. See [tags](invalidation/tags.md).
- [`stale`][pashe.Cache.__call__(stale)]: when an old result still answers. See [Stale](../options/stale.md).
- [`stampede`][pashe.Cache.__call__(stampede)]: how the callers of a key share its loads. See
  [Stampede](../options/stampede.md).
- [`load`][pashe.Cache.__call__(load)]: how much a load may cost the source. See [Load](../options/load.md).
- [`store`][pashe.Cache.__call__(store)]: which results are stored. See [Store](../options/store.md).
- [`negative`][pashe.Cache.__call__(negative)]: which errors are kept as answers. See
  [Negative](../options/negative.md).

## Methods

The function keeps its signature and gets methods, which take its arguments:

- [`get()`][pashe.CachedFunction.get]: the stored result, without a load. See [Reading](methods.md#reading).
- [`set()`][pashe.CachedFunction.set]: stores a result you know. See [Writing](methods.md#writing).
- [`refresh()`][pashe.CachedFunction.refresh]: loads now. See [Loading again](methods.md#loading-again).
- [`delete()`][pashe.CachedFunction.delete]: removes the result. See [Dropping](methods.md#dropping).
- [`invalidate_all()`][pashe.CachedFunction.invalidate_all]: drops every result of the function. See
  [invalidate_all](invalidation/invalidate-all.md).

## Methods of a class

You can cache a method too.

!!! warning "Cached methods share one entry across instances"

    The default key leaves out `self` and `cls`, so all instances share one entry for the same
    arguments. If the result depends on the instance, put it in the template, such as
    `key="user:{self.id}"`.
