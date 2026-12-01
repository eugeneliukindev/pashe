# values

```python
from pashe import AsyncCache, Cache
```

[`cache.values(...)`][pashe.Cache.values] keeps data your code writes, under keys of your own.

Needs: a [`Cache`](index.md).

## Basic usage

Some data has no function to compute it. Your code writes it in one place and reads it later in another: a session, a
one-time code, the result of a background job. Make the values once, with a name, their type and how long one is
fresh:

=== "Sync"

    ```python
    login_codes = cache.values("login_codes", str, ttl=600)
    ```

=== "Async"

    ```python
    login_codes = cache.values("login_codes", str, ttl=600)
    ```

One process writes a value:

=== "Sync"

    ```python
    login_codes.set("ada@example.com", "482913")
    ```

=== "Async"

    ```python
    await login_codes.set("ada@example.com", "482913")
    ```

Another reads it. A miss is `None`, and nothing loads:

=== "Sync"

    ```python
    assert login_codes.get("ada@example.com") == "482913"
    assert login_codes.get("bob@example.com") is None
    ```

=== "Async"

    ```python
    assert await login_codes.get("ada@example.com") == "482913"
    assert await login_codes.get("bob@example.com") is None
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="8 19"
        --8<-- "caching_functions/values_sync.py"

        --8<-- "caching_functions/values_sync.use"
        ```

    === "Async"

        ```python hl_lines="8 19"
        --8<-- "caching_functions/values_async.py"

        --8<-- "caching_functions/values_async.use"
        ```

## Parameters

| Name | What it is |
| --- | --- |
| [`name`](#name) | what the hooks call the values, a part of their keys |
| [`value_type`](codecs/types.md) | what a value is decoded as |
| [`ttl`](#ttl) | how long a value is fresh |
| [`tags`](#tags) | what drops a value |
| [`stale`](options/stale.md), [`stampede`](options/stampede.md), [`load`](options/load.md), [`store`](options/store.md), [`negative`](options/negative.md) | the groups of [pashe.options](options/index.md) |

## Methods

[What a call costs](../../deep-dive/cost.md#values) tells what each costs over Redis.

| Name | What it is |
| --- | --- |
| [`get`][pashe.Values.get] | a value, or `None` |
| [`get_many`][pashe.Values.get_many] | several in one call |
| [`get_or_load`](#get_or_load) | a value, loaded on a miss |
| [`set`][pashe.Values.set] | writes one |
| [`set_many`][pashe.Values.set_many] | writes several in one call |
| [`add`](#add) | writes only if there's none |
| [`touch`](#touch) | keeps one longer |
| [`delete`][pashe.Values.delete] | removes one |
| [`delete_many`](#delete_many) | removes several |
| [`invalidate_all`](tags.md#invalidate_all) | drops every one |

## `name`

A key is a string. In the backend it's the cache's `prefix`, the name and your key, such as
`shop:login_codes:ada@example.com`. So values of two names never share a key, and a name can't
have a colon or start with `__`. A cached function can: `key="login_codes:{email}"` is the same key
as that value, so don't start its template with the name of your values.
[`cache.fill`][pashe.Cache.fill] makes a key with a digest,
such as `cache.fill("user:{email:hmac}", email=email)`.

## `ttl`

What knows how long a value is fresh decides where you give the time.

| What knows the time | Give it |
| --- | --- |
| it's the same for each value | [`values(..., ttl=600)`][pashe.Cache.values(ttl)] |
| the value itself, such as a token | `values(..., ttl=lambda token: token.expires_in - 60)` |
| only the code that writes, such as "remember me" | `set(key, value, ttl=...)` |

Take the first that fits: a time given with each call is a time spread over your code. `set`,
`set_many`, `add` and `touch` take it, and refuse what `values(...)` refuses, such as `0` with no
window of `Stale`.

=== "Sync"

    ```python hl_lines="9"
    --8<-- "values/ttl_sync.py"

    --8<-- "values/ttl_sync.use"
    ```

=== "Async"

    ```python hl_lines="9"
    --8<-- "values/ttl_async.py"

    --8<-- "values/ttl_async.use"
    ```

## `tags`

Give the [`tags`][pashe.Cache.values(tags)] once, when you make the values. Each is a template, and
`{key}` is its only field. So `tags=["users", "user:{key}"]` gives the value of the key `1` the tags
`users` and `user:1`, and you never repeat a tag in `get` and `set`. Then
[`cache.invalidate_tags("user:1")`](tags.md#basic-usage) drops that value, and every cached
result with the tag `user:1` too.

=== "Sync"

    ```python hl_lines="5"
    --8<-- "values/tags_sync.py"

    --8<-- "values/tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="5"
    --8<-- "values/tags_async.py"

    --8<-- "values/tags_async.use"
    ```

## `get_or_load`

Does a miss have a source, but no function to decorate? Say, the key comes from a request, or the
load is a few lines inside a handler. Then call [`get_or_load`][pashe.Values.get_or_load].

=== "Sync"

    ```python hl_lines="37"
    --8<-- "caching_functions/values_load_sync.py"

    --8<-- "caching_functions/values_load_sync.use"
    ```

=== "Async"

    ```python hl_lines="40"
    --8<-- "caching_functions/values_load_async.py"

    --8<-- "caching_functions/values_load_async.use"
    ```

```text title="Timeline"
call       get_or_load   get_or_load   invalidate    get_or_load
cache      empty         Ada           drops Ada     empty
SQL        SELECT                                    SELECT
result     MISS Ada      HIT Ada                     MISS Ada
-----------+-------------+-------------+-------------+-------------> time
```

It does what a call of a cached function does: it answers from the cache, or calls the load and
stores what it returns. It takes the same options: `stale`, `stampede`, `load`, `store` and
`negative`, next to `ttl`. Why make the object once, and not per call? The calls of one `Values`
share their loads, as the calls of one cached function do. Two `Values` share nothing.

!!! tip "Got a function? Cache it instead"

    If a function loads the data, decorate it with `@cache(...)`. It builds the key and the tags
    from its arguments, and type checkers check the arguments.

## `add`

[`add`][pashe.Values.add] stores a value that calls read later, such as the first of several results: of two
processes that add one key, one stores. To run a job in one process at a time, take a
[lock](../locks.md): it's extended while the job runs and freed when it ends.

=== "Sync"

    ```python
    --8<-- "values/add_sync.py"

    --8<-- "values/add_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "values/add_async.py"

    --8<-- "values/add_async.use"
    ```

## `touch`

[`touch`][pashe.Values.touch] stores a fresh value again for a whole `ttl`, such as a session while its user is
active. It
is `False` when there is none.

=== "Sync"

    ```python
    --8<-- "values/touch_sync.py"

    --8<-- "values/touch_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "values/touch_async.py"

    --8<-- "values/touch_async.use"
    ```

## `delete_many`

[`delete_many`][pashe.Values.delete_many] removes several in one call, and tells how many there were.

=== "Sync"

    ```python
    --8<-- "values/delete_many_sync.py"

    --8<-- "values/delete_many_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "values/delete_many_async.py"

    --8<-- "values/delete_many_async.use"
    ```

## Failures

While the backend fails, a cache with a [fallback](fallback.md) answers `get` and keeps
`set` there, and the error goes to `on_error`. Without one, they raise
[`BackendError`][pashe.errors.BackendError]. `add` raises either way: a fallback in one process can't promise one
write across processes.

Think of a one-time code: "there's no code" and "we couldn't read the code" have to look different
to your code, so give such a cache no fallback.
