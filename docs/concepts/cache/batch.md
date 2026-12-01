# @cache.batch

```python
from pashe import AsyncCache, Cache
```

[`@cache.batch(...)`][pashe.Cache.batch] caches every item of a list on its own.

Needs: a [`Cache`](index.md).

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

Plain `@cache(...)` would keep one entry per list, so `[1, 2]` and `[2, 3]` share nothing. A batch keeps one per item.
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

## Differences from @cache

It takes what [`@cache`](cached.md) takes, with these differences:

| Name | What it is |
| --- | --- |
| [`key`][pashe.Cache.batch(key)] | a template of one item, such as `"user:{}"` |
| [`tags`](tags.md#batches) | templates over the item too: `["user:{}"]` |
| `negative` | none: the function leaves out what it did not find |
| `lock_for`, `refresh_early` | refused: a batch waits for its own load |
| `while_revalidate`, `if_slow` | refused: a batch loads nothing in the background |

[`CachedBatchFunction`][pashe.CachedBatchFunction] has the methods of a cached function, over items:

| Name | What it is |
| --- | --- |
| [`get`][pashe.CachedBatchFunction.get] | `get_users.get([1, 2])` is a `dict` of the ones stored |
| [`set`][pashe.CachedBatchFunction.set] | `get_users.set({1: user})` |
| [`refresh`][pashe.CachedBatchFunction.refresh] | `get_users.refresh([1, 2])`; an item your function leaves out is removed |
| [`delete`][pashe.CachedBatchFunction.delete] | `get_users.delete([1, 2])` is how many there were |
| [`invalidate_all`](tags.md#invalidate_all) | drops every item |
