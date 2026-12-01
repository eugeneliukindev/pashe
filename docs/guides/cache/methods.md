# Methods

[`CachedFunction`][pashe.CachedFunction] has methods to read, write and drop a result.
Your data changed, and the cache still holds the old result. You can write the new one, load it
now, remove it, or declare it old. These are different things, so here they are side by side.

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

```text title="Who is asked"
get       you ---> cache                  what is stored, or None
refresh   you ---> cache ---> database    a new one, even if it is fresh
set       you ---> cache                  stores yours
delete    you ---> cache                  the next call asks the database
```

`get`, `set`, `refresh` and `delete` take the same arguments as your function, so they find the same
entry.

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
| a group of results is wrong | [`cache.invalidate_tags("users")`](invalidation/tags.md) | **stays**, and answers no more | a load |
| a function that writes makes them wrong | [`@cache.invalidates(tags=["users"])`](invalidation/invalidates.md) | stays, and answers no more | a load |
| every result of a function is wrong | [`get_user.invalidate_all()`](invalidation/invalidate-all.md) | stays, and answers no more | a load |
| everything in the cache is wrong | [`cache.invalidate_all()`](invalidation/invalidate-all.md) | stays, and answers no more | a load |
| you need the space back | [`cache.delete_all()`](invalidation/delete-all.md) | **every one removed** | a load |

### Items of a batch

A [batch](batch.md) has `set`, `refresh` and `delete` too, and they take what its call takes, items:

| What happened | Call | The entries in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new results | `get_users.set({1: user})` | replaced | the new results |
| you want them loaded now | `get_users.refresh([1, 2])` | replaced; **removed** for an item your function leaves out | the new results |
| some results are wrong | `get_users.delete([1, 2])` | **removed** | a load |

## How it works

### Delete or invalidate

**`delete` removes an entry. `invalidate` declares entries old.**

`delete` needs to know the key, and takes one call for one entry. `invalidate` needs a tag alone:
it changes one version, however many entries carry the tag. An entry stored with the old one
answers no more, and stays in the backend until its TTL ends.

### Races

A load that started before your `set` or `delete` read the old data:

1. In the same process pashe knows of your write, and that load stores nothing.
2. In another process it doesn't know, and stores the old result over yours, until its TTL ends.
3. A tag has no such gap: a load stores its result under the versions of the tags it read first, so
   one that started before `invalidate_tags` is a miss in every process.

With more than one process, invalidate after a write to the source.

## Methods

### `get`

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

### `set`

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

### `refresh`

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

#### Errors

When [`refresh`][pashe.CachedFunction.refresh] fails, its error reaches you, and the stored result stays.

### `delete`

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

One write makes several results wrong? [Tags](invalidation/tags.md) find them all.
