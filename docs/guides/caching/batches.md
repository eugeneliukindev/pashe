# Batches

Some functions take many items and return a result for each: `f(items) -> {item: value}`.
[`@cache.batch(...)`][pashe.Cache.batch] caches every item on its own. A call reads all the items
in one backend call, then calls your function once with only the missing ones.

## Caching every item on its own

Say you cache a function that loads many users at once with plain `@cache(...)`. You get one entry
per list of users, so `[1, 2]` and `[2, 3]` don't share anything. A batch caches each item, so a
second list that has user 2 reads it from the cache.

=== "Sync"

    ```python hl_lines="17"
    --8<-- "caching_functions/batches_sync.py"
    ```

=== "Async"

    ```python hl_lines="17"
    --8<-- "caching_functions/batches_async.py"
    ```

The [`key`][pashe.Cache.batch(key)] is a template for one item, such as `"user:{}"`. A batch takes
the other options of `@cache(...)` too, except `negative`. Each option's page says how it works
with a batch.

## Writing and dropping items

`get`, `set`, `refresh` and `delete` take items, as the call does. After a write to the source you
can store what you know with `get_users.set({1: user})`, or load it again with
`get_users.refresh([1])`. [Writing and dropping a result](writing.md#which-one-to-take) says which
one to take.

## Recap

- `@cache.batch(...)` caches each item, reads them in one call, and loads only the missing ones.
- Next: [Values by keys of yours](values.md).
