# Batches

Plain `@cache(...)` stores one entry per list, so `[1, 2]` and `[2, 3]` share nothing.
[`@cache.batch(...)`][pashe.Cache.batch] caches every item of a list on its own.

## Basic usage

Put it on a function that takes many items and returns a result for each; `key` is a template for one item:

=== "Sync"

    ```python hl_lines="1"
    @cache.batch(ttl=300, key="name:{}")
    def get_names(user_ids: list[int]) -> dict[int, str]:
        marks = ", ".join("?" * len(user_ids))
        users = fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
        return {user["id"]: user["name"] for user in users}
    ```

=== "Async"

    ```python hl_lines="1"
    @cache.batch(ttl=300, key="name:{}")
    async def get_names(user_ids: list[int]) -> dict[int, str]:
        marks = ", ".join("?" * len(user_ids))
        users = await fetch(f"SELECT id, name FROM users WHERE id IN ({marks})", *user_ids)
        return {user["id"]: user["name"] for user in users}
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="4-5 22 25"
        --8<-- "caching_functions/batches_sync.py"

        --8<-- "caching_functions/batches_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-7 25 28"
        --8<-- "caching_functions/batches_async.py"

        --8<-- "caching_functions/batches_async.use"
        ```

## How it works

A call reads all the items at once, then calls your function with only the missing ones:

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    participant p1 as process 1
    participant p2 as process 2
    participant cache@{ "type": "collections" }
    participant db@{ "type": "database", "alias": "database" }
    p1->>cache: get_names([1])
    cache->>db: SELECT 1
    db-->>cache: Ada
    cache-->>p1: {1: "Ada"}
    p2->>cache: get_names([1, 2])
    cache->>db: SELECT 2
    db-->>cache: Bob
    cache-->>p2: {1: "Ada", 2: "Bob"}
    p2->>cache: get_names([1, 2])
    cache-->>p2: {1: "Ada", 2: "Bob"}
```

It takes what [`@cache`](cached.md) takes, all but `not_found`.

!!! tip "Leave out what you didn't find"

    An item missing from the returned `dict` is not stored, and the call has no answer for it.

## Name the entry of an item

[`key`][pashe.Cache.batch(key)] is a template of one item, such as `"user:{}"`.

## Tag the items

[`tags`][pashe.Cache.batch(tags)] are templates over the item too, such as `["user:{}"]`, as
[Invalidation](tags.md#batches) shows.

## Answer with stale items

[`stale`][pashe.Cache.batch(stale)] keeps every window, as of a function, per item. The items a call finds due refresh
in one load in the background; `if_error` and `if_slow` answer only when every missing item has a stale result: see
[Batches](options/stale.md#batches).

## Load each item once

[`stampede`][pashe.Cache.batch(stampede)] takes every option but `share_loads`, per item. `lock_ttl` locks each missing
item with no stale result, so another process loads it once: see [Batches](options/stampede.md#batches).

## Read and write items yourself

[`CachedBatchFunction`][pashe.CachedBatchFunction] has the methods of a cached function, over items:

- [`get_users.get([1, 2])`][pashe.CachedBatchFunction.get] is a `dict` of the ones stored.
- [`get_users.set({1: user})`][pashe.CachedBatchFunction.set] stores results you know.
- [`get_users.refresh([1, 2])`][pashe.CachedBatchFunction.refresh] loads them now. An item your function leaves out is
  removed.
- [`get_users.delete([1, 2])`][pashe.CachedBatchFunction.delete] removes them, and is how many there were.
- [`get_users.invalidate_all()`][pashe.CachedBatchFunction.invalidate_all] invalidates every item, as
  [Invalidate everything](tags.md#invalidate-everything) shows.
