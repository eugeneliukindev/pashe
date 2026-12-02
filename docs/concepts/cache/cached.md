# @cache

[`@cache(...)`][pashe.Cache.__call__] caches what your function returns.

!!! note ""

    What it stores is shared by every process over the backend of the cache.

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

        ```python hl_lines="30-32"
        --8<-- "caching_functions/decorator_sync.py"

        --8<-- "caching_functions/decorator_sync.use"
        ```

    === "Async"

        ```python hl_lines="33-35"
        --8<-- "caching_functions/decorator_async.py"

        --8<-- "caching_functions/decorator_async.use"
        ```

!!! warning "Don't change a result in place"

    When several calls miss the same key at once, they share one load and get the same object.
    So if one caller changes it, the others see the change. Copy a result before you change it.
    See [`share_loads`](options/stampede.md#share_loads).

## Parameters

An option you give here is used for this function in place of the cache's one; an option you leave out is the cache's.
A group replaces the cache's group as a whole: `@cache(stale=Stale(if_error=...))` has no `while_revalidate`, even
when the cache's `Stale` has one.

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`ttl`](#ttl) | that of the cache | you know how old a result may be |
| [`key`](#key) | the name of the function and its arguments | an argument has no stable text, or you read the entry by hand |
| [`tags`](#tags) | none | a write must invalidate the result |
| [`stale`](#stale) | that of the cache | an old result beats a wait or an error |
| [`stampede`](#stampede) | that of the cache: one load per key and process | many processes load one key at once |
| [`load`](#load) | that of the cache: no limit, no timeout | the source can't take many loads at once |
| [`store`](#store) | that of the cache: every result | some results mustn't be kept |
| [`not_found`](#not_found) | that of the cache: none | "not found" should be kept too |
| [`codec`](#codec) | that of the cache | this function returns another kind of type |
| [`compressor`](#compressor) | that of the cache | its results are large |
| [`cipher`](#cipher) | that of the cache | its results are secret |

### `ttl`

[`ttl`][pashe.Cache.__call__(ttl)] is how long a result is fresh: seconds, a `timedelta`, or a function of the result. A
`Duration` in a signature is either of the first two, and every time of pashe is one.

=== "Sync"

    ```python hl_lines="30"
    --8<-- "caching_functions/ttl_sync.py"

    --8<-- "caching_functions/ttl_sync.use"
    ```

=== "Async"

    ```python hl_lines="33"
    --8<-- "caching_functions/ttl_async.py"

    --8<-- "caching_functions/ttl_async.use"
    ```

#### TTL from the result

Sometimes the result itself says how long it's valid, as a token does. Then give `ttl` a function of the
result:

=== "Sync"

    ```python hl_lines="22"
    --8<-- "caching_functions/ttl_from_result_sync.py"

    --8<-- "caching_functions/ttl_from_result_sync.use"
    ```

=== "Async"

    ```python hl_lines="22"
    --8<-- "caching_functions/ttl_from_result_async.py"

    --8<-- "caching_functions/ttl_from_result_async.use"
    ```

#### NotFound TTL

If your function gives a result a negative TTL, pashe doesn't store it, and the error goes to
`on_error`. To leave a result out on purpose, use
[`Store(when=...)`](options/store.md#basic-usage).

### `key`

It names the entry of a call: see [key](key.md).

### `tags`

What drops the result after a write: see [tags](tags.md).

### `stale`

It lets an old result answer: see [Stale](options/stale.md).

### `stampede`

It keeps a load from running many times at once: see [Stampede](options/stampede.md).

### `load`

It limits the loads that run: see [Load](options/load.md).

### `store`

It chooses the results to store: see [Store](options/store.md).

### `not_found`

It stores "there's no such data": see [NotFound](options/not-found.md).

### `codec`

[`codec`][pashe.Cache.__call__(codec)] is the format of this function's results, in place of the cache's. Each of
`codec`, `compressor` and `cipher` is taken on its own, the first one given:

| | the function gives it | only the cache gives it | nobody does |
| --- | --- | --- | --- |
| `codec` | the function's | the cache's | [`JSONCodec`](codecs/json.md) |
| `compressor` | the function's | the cache's | [`NoOpCompressor`](compressors/index.md#noopcompressor) |
| `cipher` | the function's | the cache's | [`NoOpCipher`](ciphers/index.md#noopcipher) |

A function that gives a `cipher` alone still has the codec and the compressor of the cache. `None` is the same as not
given; to switch off what the cache has, give `NoOpCompressor()` or `NoOpCipher()`. One cache may store JSON, pages as they
are and encrypted emails:

=== "Sync"

    ```python hl_lines="35 40 46"
    --8<-- "caching_functions/override_sync.py"

    --8<-- "caching_functions/override_sync.use"
    ```

=== "Async"

    ```python hl_lines="38 43 49"
    --8<-- "caching_functions/override_async.py"

    --8<-- "caching_functions/override_async.use"
    ```

The types are checked by the codec of the function. Change it, and the results stored before are misses. See
[Codecs](codecs/index.md).

### `compressor`

[`compressor`][pashe.Cache.__call__(compressor)] shrinks this function's results, in place of the cache's, such as of one
huge report. `NoOpCompressor()` leaves them as they are. See [Compressors](compressors/index.md).

### `cipher`

[`cipher`][pashe.Cache.__call__(cipher)] encrypts this function's results, in place of the cache's. `NoOpCipher()` leaves
them readable. See [Ciphers](ciphers/index.md).

!!! tip "A secret of every function belongs to the cache"

    A function is easy to forget. Give the cipher to the [cache](index.md#cipher) when most of its results are personal,
    and to the functions when a few are.

## Methods

The function becomes a [`CachedFunction`][pashe.CachedFunction]: it keeps its signature and gets methods, which take
its arguments.

### `get`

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

### `set`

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

### `refresh`

[`get_name.refresh(1)`][pashe.CachedFunction.refresh] runs the function now, whatever is stored, and stores what it returns.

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

### `delete`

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

### `invalidate_all`

It drops every result of the function: see [`invalidate_all`](tags.md#invalidate_all).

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

```text title="delete, in another process"
          reader                      @cache           database                     writer
            |                           |                 |                           |
            |--- get_price("Kettle") -->|---- SELECT ---->|                           |
            |                           |<------ 40 ------|                           |
            |                           |                 |<------- UPDATE: 45 -------|
            |                           |<-------- get_price.delete("Kettle") --------|
            |<----------- 40 -----------|                 |                           |
            |                           |                 |                           |
            |--- get_price("Kettle") -->|                 |                           |
            |<----------- 40 -----------|                 |                           |
```

```text title="invalidate_tags, in another process"
          reader                      @cache           database                     writer
            |                           |                 |                           |
            |--- get_price("Kettle") -->|---- SELECT ---->|                           |
            |                           |<------ 40 ------|                           |
            |                           |                 |<------- UPDATE: 45 -------|
            |                           |<-------- invalidate_tags("Kettle") ---------|
            |<----------- 40 -----------|                 |                           |
            |                           |                 |                           |
            |--- get_price("Kettle") -->|---- SELECT ---->|                           |
            |<----------- 45 -----------|<------ 45 ------|                           |
```

## Caching methods

You can cache a method too.

!!! warning "Cached methods share one entry across instances"

    The default key leaves out `self` and `cls`, so all instances share one entry for the same
    arguments. If the result depends on the instance, put it in the template, such as
    `key="user:{self.id}"`.

## Choosing a method

!!! tip "Not sure? Invalidate by tag"

    One write often makes several results wrong: the user, the list of users, the page of a team. A
    tag finds them all, and `delete` has to name each one.

```text title="Who is asked"
call       get           refresh       set           delete
cache      reads         stores        stores        removes
SQL                      SELECT
```

| What happened | Call | The entry in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new result | `get_user.set(user, 1)` | replaced | the new result |
| you want it loaded now | `get_user.refresh(1)` | replaced | the new result |
| one result is wrong | `get_user.delete(1)` | **removed** | a load |
| a group of results is wrong | [`cache.invalidate_tags("users")`](tags.md#basic-usage) | **stays**, and answers no more | a load |
| a function that writes makes them wrong | [`@cache.invalidates(tags=["users"])`](tags.md#invalidates) | stays, and answers no more | a load |
| every result of a function is wrong | [`get_user.invalidate_all()`](tags.md#invalidate_all) | stays, and answers no more | a load |
| everything in the cache is wrong | [`cache.invalidate_all()`](tags.md#invalidate_all) | stays, and answers no more | a load |
| you need the space back | [`cache.delete_all()`](tags.md#delete_all) | **every one removed** | a load |
