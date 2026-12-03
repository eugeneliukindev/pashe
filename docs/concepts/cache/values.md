# Values

Some data has no function to compute it: your code writes it in one place and reads it later in another, such as a
session, a one-time code or the result of a background job.
[`cache.values(...)`][pashe.Cache.values] stores data your code writes, under keys of your own.

## Basic usage

Make the values once, with a name, their type and how long one is fresh, then set and get them by key:

=== "Sync"

    ```python hl_lines="1"
    login_codes = cache.values("login_codes", str, ttl=600)

    login_codes.set("ada@example.com", "482913")  # one process writes a value

    assert login_codes.get("ada@example.com") == "482913"  # another reads it
    assert login_codes.get("bob@example.com") is None
    ```

=== "Async"

    ```python hl_lines="1"
    login_codes = cache.values("login_codes", str, ttl=600)

    await login_codes.set("ada@example.com", "482913")  # one process writes a value

    assert await login_codes.get("ada@example.com") == "482913"  # another reads it
    assert await login_codes.get("bob@example.com") is None
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="8 12 16 19"
        --8<-- "caching_functions/values_sync.py"

        --8<-- "caching_functions/values_sync.use"
        ```

    === "Async"

        ```python hl_lines="8 19"
        --8<-- "caching_functions/values_async.py"

        --8<-- "caching_functions/values_async.use"
        ```

## How it works

One process writes a value, and another reads it. A miss is `None`, and nothing loads.

[`value_type`][pashe.Cache.values(value_type)] is what a value is decoded as, as [Types](codecs/types.md) tells.
Besides its own, it takes the options of a cached function, such as `stale` and `codec`, as
[Options](options/index.md) tells.

## Name the values

A key is a string. In the backend it's the cache's `prefix`, the [`name`][pashe.Cache.values(name)] and your key,
such as `shop:login_codes:ada@example.com`. So values of two names never share a key, and a name can't have a colon or
start with `__`. A cached function can: `key="login_codes:{email}"` is the same key as that value, so don't start its
template with the name of your values. [`cache.format`][pashe.Cache.format] makes a key with a digest, such as
`cache.format("user:{email:hmac}", email=email)`.

## Set how long a value lives

What knows how long a value is fresh decides where you give the time.

| What knows the time | Give it |
| --- | --- |
| it's the same for each value | [`values(..., ttl=600)`][pashe.Cache.values(ttl)] |
| the value itself, such as a token | `values(..., ttl=lambda token: token.expires_in - 60)` |
| only the code that writes, such as "remember me" | `set(key, value, ttl=...)` |

Take the first that fits: a time given with each call is a time spread over your code. `set`,
`set_many`, `add` and `touch` take it, and refuse what `values(...)` refuses, such as `0` with no
stale window of `Stale`.

=== "Sync"

    ```python hl_lines="5 9"
    --8<-- "values/ttl_sync.py"

    --8<-- "values/ttl_sync.use"
    ```

=== "Async"

    ```python hl_lines="5 9"
    --8<-- "values/ttl_async.py"

    --8<-- "values/ttl_async.use"
    ```

## Tag the values

Give the [`tags`][pashe.Cache.values(tags)] once, when you make the values. Each is a template, and
`{key}` is its only field. So `tags=["users", "user:{key}"]` gives the value of the key `1` the tags
`users` and `user:1`, and you never repeat a tag in `get` and `set`. Then
[`cache.invalidate_tags("user:1")`](tags.md#basic-usage) invalidates that value, and every cached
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

## Read and write values

- [`get`][pashe.Values.get] gives a value, or `None`.
- [`get_many`][pashe.Values.get_many] gives several in one call.
- [`set`][pashe.Values.set] writes one.
- [`set_many`][pashe.Values.set_many] writes several in one call.

[What a call costs](../../deep-dive/cost.md#values) tells what each costs over Redis.

## Load a value on a miss

Does a miss have a source, but no function to decorate? Say, the key comes from a request, or the
load is a few lines inside a handler. Then call [`get_or_load`][pashe.Values.get_or_load].

=== "Sync"

    ```python hl_lines="30 37 41"
    --8<-- "caching_functions/values_load_sync.py"

    --8<-- "caching_functions/values_load_sync.use"
    ```

=== "Async"

    ```python hl_lines="40"
    --8<-- "caching_functions/values_load_async.py"

    --8<-- "caching_functions/values_load_async.use"
    ```

It does what a call of a cached function does: it answers from the cache, or calls the load and
stores what it returns. It takes the same options: `stale`, `stampede`, `load`, `store` and
`not_found`, next to `ttl`. Why make the object once, and not per call? The calls of one `Values`
share their loads, as the calls of one cached function do. Two `Values` share nothing.

!!! tip "Got a function? Cache it instead"

    If a function loads the data, decorate it with `@cache(...)`. It builds the key and the tags
    from its arguments, and type checkers check the arguments.

## Store only the first value

[`add`][pashe.Values.add] stores a value that calls read later, such as the first of several results: of two
processes that add one key, one stores. To run a job in one process at a time, take a
[lock](../locks.md): it's extended while the job runs and freed when it ends.

=== "Sync"

    ```python hl_lines="7-8"
    --8<-- "values/add_sync.py"

    --8<-- "values/add_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-8"
    --8<-- "values/add_async.py"

    --8<-- "values/add_async.use"
    ```

## Keep a value alive

[`touch`][pashe.Values.touch] stores a fresh value again for a whole `ttl`, such as a session while its user is
active. It
is `False` when there is none.

=== "Sync"

    ```python hl_lines="8-9"
    --8<-- "values/touch_sync.py"

    --8<-- "values/touch_sync.use"
    ```

=== "Async"

    ```python hl_lines="8-9"
    --8<-- "values/touch_async.py"

    --8<-- "values/touch_async.use"
    ```

## Remove values

[`delete`][pashe.Values.delete] removes one. [`delete_many`][pashe.Values.delete_many] removes several in one call, and
tells how many there were.

=== "Sync"

    ```python hl_lines="8"
    --8<-- "values/delete_many_sync.py"

    --8<-- "values/delete_many_sync.use"
    ```

=== "Async"

    ```python hl_lines="8"
    --8<-- "values/delete_many_async.py"

    --8<-- "values/delete_many_async.use"
    ```

`invalidate_all` invalidates every value, as [Invalidate everything](tags.md#invalidate-everything) shows.

## Failures

While the backend fails, a cache with a [fallback](fallback.md) answers `get` and stores
`set` there, and the error goes to `on_error`. Without one, they raise
[`BackendError`][pashe.errors.BackendError]. `add` raises either way: a fallback in one process can't promise one
write across processes.

Think of a one-time code: "there's no code" and "we couldn't read the code" have to look different
to your code, so give such a cache no fallback.
