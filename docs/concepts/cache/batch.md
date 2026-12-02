# @cache.batch

[`@cache.batch(...)`][pashe.Cache.batch] caches every item of a list on its own.

| | |
| --- | --- |
| Import | `from pashe import AsyncCache, Cache` |
| Needs | a [`Cache`](index.md) |

## Basic usage

Some functions take many items and return a result for each:

=== "Sync"

    ```python
    def get_names(user_ids: list[int]) -> dict[int, str]:
        marks = ", ".join("?" * len(user_ids))
        users = fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
        return {user["id"]: user["name"] for user in users}
    ```

=== "Async"

    ```python
    async def get_names(user_ids: list[int]) -> dict[int, str]:
        marks = ", ".join("?" * len(user_ids))
        users = await fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
        return {user["id"]: user["name"] for user in users}
    ```

Plain `@cache(...)` would store one entry per list, so `[1, 2]` and `[2, 3]` share nothing. A batch stores one per item.
Put `@cache.batch(ttl=300, key="name:{}")` on it: the `key` is a template for one item. A call reads all the items
at once, then calls your function with only the missing ones:

```text title="Timeline"
        process 1           process 2                     @cache             database
            |                   |                           |                   |
            |--------------- get_names([1]) --------------->|---- SELECT 1 ---->|
            |<----------------- {1: "Ada"} -----------------|<------ Ada -------|
            |                   |                           |                   |
            |                   |---- get_names([1, 2]) --->|---- SELECT 2 ---->|
            |                   |<-- {1: "Ada", 2: "Bob"} --|<------ Bob -------|
            |                   |                           |                   |
            |                   |---- get_names([1, 2]) --->|                   |
            |                   |<-- {1: "Ada", 2: "Bob"} --|                   |
```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="25"
        --8<-- "caching_functions/batches_sync.py"

        --8<-- "caching_functions/batches_sync.use"
        ```

    === "Async"

        ```python hl_lines="28"
        --8<-- "caching_functions/batches_async.py"

        --8<-- "caching_functions/batches_async.use"
        ```

## Parameters

It takes what [`@cache`](cached.md#parameters) takes, with these differences.

### `key`

[`key`][pashe.Cache.batch(key)] is a template of one item, such as `"user:{}"`.

### `tags`

They are templates over the item too, such as `["user:{}"]`: see [tags](tags.md#batches).

### `stale`

It takes `if_error`. It refuses `while_revalidate` and `if_slow`: a batch loads nothing in the background.

### `stampede`

It refuses `lock_ttl` and `refresh_early`: a batch waits for its own load.

### `not_found`

A batch takes none: the function leaves out what it did not find.

### `codec`

It takes the place of the cache's, as [of a function](cached.md#codec), for each item.

### `compressor`

It takes the place of the cache's, as [of a function](cached.md#compressor), for each item.

### `cipher`

It takes the place of the cache's, as [of a function](cached.md#cipher), for each item.

## Methods

[`CachedBatchFunction`][pashe.CachedBatchFunction] has the methods of a cached function, over items.

### `get`

[`get_users.get([1, 2])`][pashe.CachedBatchFunction.get] is a `dict` of the ones stored.

### `set`

[`get_users.set({1: user})`][pashe.CachedBatchFunction.set] stores results you know.

### `refresh`

[`get_users.refresh([1, 2])`][pashe.CachedBatchFunction.refresh] loads them now. An item your function leaves out is
removed.

### `delete`

[`get_users.delete([1, 2])`][pashe.CachedBatchFunction.delete] removes them, and is how many there were.

### `invalidate_all`

It drops every item: see [`invalidate_all`](tags.md#invalidate_all).
