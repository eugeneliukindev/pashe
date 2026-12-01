# batch

[`@cache.batch(...)`][pashe.Cache.batch] caches every item of a list on its own.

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
who        process 1     process 2     process 2
call       [1]           [1, 2]        [1, 2]
cache      empty         1             1, 2
SQL        SELECT 1      SELECT 2
result     MISS 1        HIT 1         HIT 1
                         MISS 2        HIT 2
-----------+-------------+-------------+-------------> time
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

- [`ttl`][pashe.Cache.batch(ttl)]: how long an item is fresh. See [ttl](ttl.md).
- [`key`][pashe.Cache.batch(key)]: names the entry of an item, such as `"user:{}"`.
- [`tags`][pashe.Cache.batch(tags)]: what drops an item. See [tags](invalidation/tags.md#batches).
- [`stale`][pashe.Cache.batch(stale)]: when an old result still answers. See [Stale](../options/stale.md).
- [`stampede`][pashe.Cache.batch(stampede)]: how the callers of a key share its loads. See
  [Stampede](../options/stampede.md).
- [`load`][pashe.Cache.batch(load)]: how much a load may cost the source. See [Load](../options/load.md).
- [`store`][pashe.Cache.batch(store)]: which results are stored. See [Store](../options/store.md).

There's no `negative`: your function leaves out what it didn't find. The page of each option says how it works with a
batch.

## Methods

They take items, as the call does. [Which call to take](methods.md#which-call-to-take) compares them:

- [`get()`][pashe.CachedBatchFunction.get]: the stored results of items, without a load.
- [`set()`][pashe.CachedBatchFunction.set]: stores results you know: `get_users.set({1: user})`.
- [`refresh()`][pashe.CachedBatchFunction.refresh]: loads items now: `get_users.refresh([1])`.
- [`delete()`][pashe.CachedBatchFunction.delete]: removes items.
- [`invalidate_all()`][pashe.CachedBatchFunction.invalidate_all]: drops every item.
