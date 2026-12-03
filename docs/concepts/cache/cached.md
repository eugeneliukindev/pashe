# Functions

A function that asks a database asks it on every call.
[`@cache(...)`][pashe.Cache.__call__] caches what your function returns.

!!! note ""

    What it stores is shared by every process over the backend of the cache.

## Basic usage

Decorate the function: `ttl` is how long a result stays fresh, and `key` names the entry of a call:

=== "Sync"

    ```python hl_lines="1"
    @cache(ttl=300, key="user:{user_id}")
    def get_user(user_id: int) -> dict:
        return fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)


    assert get_user(1) == {"id": 1, "name": "Ada"}  # MISS: asks the database, keeps it for 300 s
    assert get_user(1) == {"id": 1, "name": "Ada"}  # HIT: from the cache
    assert get_user(2) == {"id": 2, "name": "Bob"}  # MISS: another key
    ```

=== "Async"

    ```python hl_lines="1"
    @cache(ttl=300, key="user:{user_id}")
    async def get_user(user_id: int) -> dict:
        return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)


    assert await get_user(1) == {"id": 1, "name": "Ada"}  # MISS: asks the database, keeps it for 300 s
    assert await get_user(1) == {"id": 1, "name": "Ada"}  # HIT: from the cache
    assert await get_user(2) == {"id": 2, "name": "Bob"}  # MISS: another key
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="27 30-32"
        --8<-- "caching_functions/decorator_sync.py"

        --8<-- "caching_functions/decorator_sync.use"
        ```

    === "Async"

        ```python hl_lines="30 33-35"
        --8<-- "caching_functions/decorator_async.py"

        --8<-- "caching_functions/decorator_async.use"
        ```

## How it works

You call it as before. The first call finds nothing and runs the function: a `MISS`. The next one finds the result: a
`HIT`, and the database isn't asked.

!!! failure "Don't: change a result in place"

    Calls that miss one key at once share one load, and so one object: see
    [`share_loads`](options/stampede.md#share-one-load-in-a-process).

    ```python hl_lines="15"
    --8<-- "mistakes/shared_result_wrong.py"

    --8<-- "mistakes/shared_result_wrong.use"
    ```

!!! success "Do: change a copy"

    ```python hl_lines="15"
    --8<-- "mistakes/shared_result_right.py"

    --8<-- "mistakes/shared_result_right.use"
    ```

The function becomes a [`CachedFunction`][pashe.CachedFunction]: it keeps its signature and gets methods, which take
its arguments. Every option of the cache, such as [`ttl`][pashe.Cache.__call__(ttl)] or
[`stale`][pashe.Cache.__call__(stale)], is given here for this function alone, as [Options](options/index.md) tells.

## Name the entry

[`key`][pashe.Cache.__call__(key)] names the entry of a call: a `str.format` template over the arguments, such as
`key="user:{user_id}"`, so `get_user(1)` is stored under `user:1`. Without it, pashe makes one of the name of the
function and its arguments. [Keys](key.md) tells of fields, digests and the default key.

## Tag the result

[`tags`][pashe.Cache.__call__(tags)] name what a result is about, as templates over the arguments, such as
`tags=["user:{user_id}"]`. Then [`cache.invalidate_tags("user:1")`](tags.md#invalidate-by-tag) makes every result
tagged `user:1` a miss: see [Invalidation](tags.md).

## Read a result without loading it

[`get_name.get(1)`][pashe.CachedFunction.get] is not a call of the function: it reads the fresh
result and loads nothing. It's
`None` when there's none, and `get_name(1)` loads then.

=== "Sync"

    ```python hl_lines="35 37"
    --8<-- "methods/get_sync.py"

    --8<-- "methods/get_sync.use"
    ```

=== "Async"

    ```python hl_lines="38 40"
    --8<-- "methods/get_async.py"

    --8<-- "methods/get_async.use"
    ```

## Store a result you know

You know the new result, so nobody has to ask for it: [`get_name.set(result, ...)`][pashe.CachedFunction.set] stores it
under the call those arguments make, fresh for the `ttl` of the function.

=== "Sync"

    ```python hl_lines="45"
    --8<-- "methods/set_sync.py"

    --8<-- "methods/set_sync.use"
    ```

=== "Async"

    ```python hl_lines="48"
    --8<-- "methods/set_async.py"

    --8<-- "methods/set_async.use"
    ```

A load in another process may store the old result over yours: see [Races](#races).

## Load a result now

[`get_name.refresh(1)`][pashe.CachedFunction.refresh] runs the function now, whatever is stored, and stores what it
returns.

=== "Sync"

    ```python hl_lines="45"
    --8<-- "methods/refresh_sync.py"

    --8<-- "methods/refresh_sync.use"
    ```

=== "Async"

    ```python hl_lines="48"
    --8<-- "methods/refresh_async.py"

    --8<-- "methods/refresh_async.use"
    ```

When [`refresh`][pashe.CachedFunction.refresh] fails, its error reaches you, and the stored result stays.

## Remove a wrong result

One result is wrong: [`get_name.delete(1)`][pashe.CachedFunction.delete] removes it, and the next call loads.

=== "Sync"

    ```python hl_lines="45-46"
    --8<-- "methods/delete_sync.py"

    --8<-- "methods/delete_sync.use"
    ```

=== "Async"

    ```python hl_lines="48-49"
    --8<-- "methods/delete_async.py"

    --8<-- "methods/delete_async.use"
    ```

One write makes several results wrong? [Tags](tags.md#basic-usage) find them all.
[`get_name.invalidate_all()`][pashe.CachedFunction.invalidate_all] invalidates every result of the function, as
[Invalidate everything](tags.md#invalidate-everything) shows.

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

With more than one process, invalidate after a write to the source:

=== "delete, in another process"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant reader
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        participant writer
        reader->>cache: get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        writer->>db: UPDATE: 45
        writer->>cache: get_price.delete("Kettle")
        cache-->>reader: 40
        reader->>cache: get_price("Kettle")
        cache-->>reader: 40
    ```

=== "invalidate_tags, in another process"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant reader
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        participant writer
        reader->>cache: get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        writer->>db: UPDATE: 45
        writer->>cache: invalidate_tags("Kettle")
        cache-->>reader: 40
        reader->>cache: get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 45
        cache-->>reader: 45
    ```

## Caching methods

You can cache a method too.

!!! failure "Don't: leave the instance out of the key of a method"

    The default key leaves out `self` and `cls` too, so every instance shares one entry for the same arguments.

    ```python hl_lines="12"
    --8<-- "mistakes/method_key_wrong.py"

    --8<-- "mistakes/method_key_wrong.use"
    ```

!!! success "Do: put what the result depends on in the key"

    ```python hl_lines="12"
    --8<-- "mistakes/method_key_right.py"

    --8<-- "mistakes/method_key_right.use"
    ```

## Choosing a method

!!! tip "Not sure? Invalidate by tag"

    One write often makes several results wrong: the user, the list of users, the page of a team. A
    tag finds them all, and `delete` has to name each one.

| Who is asked | `get` | `refresh` | `set` | `delete` |
| --- | --- | --- | --- | --- |
| the cache | reads | stores | stores | removes |
| SQL | | `SELECT` | | |

| What happened | Call | The entry in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new result | `get_user.set(user, 1)` | replaced | the new result |
| you want it loaded now | `get_user.refresh(1)` | replaced | the new result |
| one result is wrong | `get_user.delete(1)` | **removed** | a load |
| a group of results is wrong | [`cache.invalidate_tags("users")`](tags.md#basic-usage) | **stays**, and answers no more | a load |
| a function that writes makes them wrong | [`@cache.invalidates(tags=["users"])`](tags.md#invalidate-after-a-write) | stays, and answers no more | a load |
| every result of a function is wrong | [`get_user.invalidate_all()`](tags.md#invalidate-everything) | stays, and answers no more | a load |
| everything in the cache is wrong | [`cache.invalidate_all()`](tags.md#invalidate-everything) | stays, and answers no more | a load |
| you need the space back | [`cache.delete_all()`](tags.md#free-the-space) | **every one removed** | a load |
