# values

Some data has no function to compute it. Your code writes it in one place and reads it later in
another: a session, a one-time code, the result of a background job. That's what
[`cache.values(...)`][pashe.Cache.values] is for.

## `Values`

Make it once, and work with keys of your own:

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

You give it three things:

1. A name: what the hooks call these values. `invalidate_all` drops every value of that name.
2. The type of a value: what pashe decodes.
3. How long a value is fresh.

A miss is `None`, and nothing loads.

### Keys

A key is a string. In the backend it's the cache's `prefix`, the name and your key, such as
`shop:login_codes:ada@example.com`. So values of two names never share a key, and a name can't
have a colon or start with `__`. A cached function can: `key="login_codes:{email}"` is the same key
as that value, so don't start its template with the name of your values.
[`cache.fill`][pashe.Cache.fill] makes a key with a digest,
such as `cache.fill("user:{email:hmac}", email=email)`.

## Methods

| You want | Call |
| --- | --- |
| to read one, or several in one call | `get(key)`, `get_many(keys)` |
| to write one, or several in one call | `set(key, value)`, `set_many({key: value})` |
| to write only if there's none | `add(key, value)` |
| to keep one longer | `touch(key)` |
| to remove one, or several | `delete(key)`, `delete_many(keys)` |
| to read one, and load it on a miss | `get_or_load(key, load)` |
| to drop every one | `invalidate_all()` |

The [API reference](../../reference/caches.md#values) tells what each returns and raises,
and [What a call costs](../../deep-dive/cost.md#values) what it costs over Redis.

### `add` or a lock

[`add`][pashe.Values.add] stores a value that calls read later, such as the first of several results: of two
processes that add one key, one stores. To run a job in one process at a time, take a
[lock](../locks.md): it's extended while the job runs and freed when it ends.

## `ttl`

| What knows the time | Give it |
| --- | --- |
| it's the same for each value | [`values(..., ttl=600)`][pashe.Cache.values(ttl)] |
| the value itself, such as a token | `values(..., ttl=lambda token: token.expires_in - 60)` |
| only the code that writes, such as "remember me" | `set(key, value, ttl=...)` |

Take the first that fits: a time given with each call is a time spread over your code. `set`,
`set_many`, `add` and `touch` take it, and refuse what `values(...)` refuses, such as `0` with no
window of `Stale`.

## `tags`

Give the [`tags`][pashe.Cache.values(tags)] once, when you make the values. Each is a template, and
`{key}` is its only field. So `tags=["users", "user:{key}"]` gives the value of the key `1` the tags
`users` and `user:1`, and you never repeat a tag in `get` and `set`. Then
[`cache.invalidate_tags("user:1")`](invalidation/tags.md) drops that value, and every cached
result with the tag `user:1` too.

## `get_or_load`

Does a miss have a source, but no function to decorate? Say, the key comes from a request, or the
load is a few lines inside a handler. Then call [`get_or_load`][pashe.Values.get_or_load]:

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

It does what a call of a cached function does: it answers from the cache, or calls the load and
stores what it returns. It takes the same options: `stale`, `stampede`, `load`, `store` and
`negative`, next to `ttl`. Why make the object once, and not per call? The calls of one `Values`
share their loads, as the calls of one cached function do. Two `Values` share nothing.

!!! tip "Got a function? Cache it instead"

    If a function loads the data, decorate it with `@cache(...)`. It builds the key and the tags
    from its arguments, and type checkers check the arguments.

## Failures

While the backend fails, a cache with a [fallback](fallback.md) answers `get` and keeps
`set` there, and the error goes to `on_error`. Without one, they raise
[`BackendError`][pashe.errors.BackendError]. `add` raises either way.

Think of a one-time code: "there's no code" and "we couldn't read the code" have to look different
to your code, so give such a cache no fallback.
