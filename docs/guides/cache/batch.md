# batch

Some functions take many items and return a result for each: `f(items) -> {item: value}`.
[`@cache.batch(...)`][pashe.Cache.batch] caches every item on its own. A call reads all the items
in one backend call, then calls your function once with only the missing ones.

!!! abstract "API Reference"

    [`Cache.batch`][pashe.Cache.batch] -
    [`CachedBatchFunction`][pashe.CachedBatchFunction]

## `key`

Say you cache a function that loads many users at once with plain `@cache(...)`. You get one entry
per list of users, so `[1, 2]` and `[2, 3]` don't share anything. A batch caches each item, so a
second list that has user 2 reads it from the cache.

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

```text title="Who is asked"
get_names([1])      1 ---> cache ---> database    Ada

get_names([1, 2])   1 ---> cache                  Ada
                    2 ---> cache ---> database    Bob

get_names([1, 2])   1 ---> cache                  Ada
                    2 ---> cache                  Bob
```

The [`key`][pashe.Cache.batch(key)] is a template for one item, such as `"user:{}"`.

## Other options

A batch takes
the other options of `@cache(...)` too, except `negative`. Each option's page says how it works
with a batch.

## Methods

`get`, `set`, `refresh` and `delete` take items, as the call does. After a write to the source you
can store what you know with `get_users.set({1: user})`, or load it again with
`get_users.refresh([1])`. [Writing and dropping a result](methods/index.md#which-call-to-take) says which
one to take.
