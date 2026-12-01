# Reading and writing

[`CachedFunction`][pashe.CachedFunction], which `@cache(...)` makes, has methods to read, write and drop a result.

## Basic usage

Your data changed, and the cache still holds the old result:

=== "Sync"

    ```python
    assert get_name(1) == "Ada"  # MISS: asks the database, keeps it for 60 s
    rename(1, "Grace")           # changes the database
    assert get_name(1) == "Ada"  # HIT: the old name
    ```

=== "Async"

    ```python
    assert await get_name(1) == "Ada"  # MISS: asks the database, keeps it for 60 s
    await rename(1, "Grace")           # changes the database
    assert await get_name(1) == "Ada"  # HIT: the old name
    ```

Load it again, write the new one, or remove it. The methods take the arguments of the function, so they find the
same entry:

=== "Sync"

    ```python
    get_name.refresh(1)       # asks the database now, and stores "Grace"
    get_name.set("Grace", 1)  # stores what you know
    get_name.delete(1)        # the next call asks the database
    ```

=== "Async"

    ```python
    await get_name.refresh(1)       # asks the database now, and stores "Grace"
    await get_name.set("Grace", 1)  # stores what you know
    await get_name.delete(1)        # the next call asks the database
    ```

```text title="Who is asked"
call       get           refresh       set           delete
cache      reads         stores        stores        removes
SQL                      SELECT
```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="34"
        --8<-- "caching_functions/writing_sync.py"

        --8<-- "caching_functions/writing_sync.use"
        ```

    === "Async"

        ```python hl_lines="37"
        --8<-- "caching_functions/writing_async.py"

        --8<-- "caching_functions/writing_async.use"
        ```

## Methods

- [`get()`][pashe.CachedFunction.get]: the stored result, without a load. See [Reading](#reading).
- [`set()`][pashe.CachedFunction.set]: stores a result you know. See [Writing](#writing).
- [`refresh()`][pashe.CachedFunction.refresh]: runs the function now. See [Loading again](#loading-again).
- [`delete()`][pashe.CachedFunction.delete]: removes the result. See [Dropping](#dropping).
- [`invalidate_all()`][pashe.CachedFunction.invalidate_all]: drops every result of the function. See
  [invalidate_all](invalidation.md#everything).

## Reading

[`get_name.get(1)`][pashe.CachedFunction.get] is not a call of the function: it reads the fresh
result and loads nothing. It's
`None` when there's none, and `get_name(1)` loads then.

=== "Sync"

    ```python
    --8<-- "methods/get_sync.py"

    --8<-- "methods/get_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/get_async.py"

    --8<-- "methods/get_async.use"
    ```

## Writing

You know the new result, so nobody has to ask for it: [`get_name.set(result, ...)`][pashe.CachedFunction.set] stores it
under the call those arguments make, fresh for the `ttl` of the function.

=== "Sync"

    ```python
    --8<-- "methods/set_sync.py"

    --8<-- "methods/set_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/set_async.py"

    --8<-- "methods/set_async.use"
    ```

A load in another process may store the old result over yours: see [Races](#races).

## Loading again

[`get_name.refresh(1)`][pashe.CachedFunction.refresh] runs the function now, whatever is stored, and stores what it returns.

=== "Sync"

    ```python
    --8<-- "methods/refresh_sync.py"

    --8<-- "methods/refresh_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/refresh_async.py"

    --8<-- "methods/refresh_async.use"
    ```

When [`refresh`][pashe.CachedFunction.refresh] fails, its error reaches you, and the stored result stays.

## Dropping

One result is wrong: [`get_name.delete(1)`][pashe.CachedFunction.delete] removes it, and the next call loads.

=== "Sync"

    ```python
    --8<-- "methods/delete_sync.py"

    --8<-- "methods/delete_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/delete_async.py"

    --8<-- "methods/delete_async.use"
    ```

One write makes several results wrong? [Tags](invalidation.md#tags) find them all.

## Delete or invalidate

**`delete` removes an entry. `invalidate` declares entries old.**

`delete` needs to know the key, and takes one call for one entry. `invalidate` needs a tag alone:
it changes one version, however many entries carry the tag. An entry stored with the old one
answers no more, and stays in the backend until its TTL ends.

## Races

A load that started before your `set` or `delete` read the old data:

1. In the same process pashe knows of your write, and that load stores nothing.
2. In another process it doesn't know, and stores the old result over yours, until its TTL ends.
3. A tag has no such gap: a load stores its result under the versions of the tags it read first, so
   one that started before `invalidate_tags` is a miss in every process.

With more than one process, invalidate after a write to the source.

## Which call to take

!!! tip "Not sure? Invalidate by tag"

    One write often makes several results wrong: the user, the list of users, the page of a team. A
    tag finds them all, and `delete` has to name each one.

### Results of a function

| What happened | Call | The entry in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new result | `get_user.set(user, 1)` | replaced | the new result |
| you want it loaded now | `get_user.refresh(1)` | replaced | the new result |
| one result is wrong | `get_user.delete(1)` | **removed** | a load |
| a group of results is wrong | [`cache.invalidate_tags("users")`](invalidation.md#tags) | **stays**, and answers no more | a load |
| a function that writes makes them wrong | [`@cache.invalidates(tags=["users"])`](invalidation.md#after-a-write) | stays, and answers no more | a load |
| every result of a function is wrong | [`get_user.invalidate_all()`](invalidation.md#everything) | stays, and answers no more | a load |
| everything in the cache is wrong | [`cache.invalidate_all()`](invalidation.md#everything) | stays, and answers no more | a load |
| you need the space back | [`cache.delete_all()`](invalidation.md#removing-entries) | **every one removed** | a load |

### Items of a batch

A [batch](batches.md) has `set`, `refresh` and `delete` too, and they take what its call takes, items:

| What happened | Call | The entries in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new results | `get_users.set({1: user})` | replaced | the new results |
| you want them loaded now | `get_users.refresh([1, 2])` | replaced; **removed** for an item your function leaves out | the new results |
| some results are wrong | `get_users.delete([1, 2])` | **removed** | a load |
