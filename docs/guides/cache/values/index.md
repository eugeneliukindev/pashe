# values

Some data has no function to compute it. Your code writes it in one place and reads it later in
another: a session, a one-time code, the result of a background job. That's what
[`cache.values(...)`][pashe.Cache.values] is for.

!!! abstract "API Reference"

    [`Cache.values`][pashe.Cache.values] -
    [`Values`][pashe.Values]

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

[What a call costs](../../../deep-dive/cost.md#values) tells what each costs over Redis.

## Failures

While the backend fails, a cache with a [fallback](../fallback.md) answers `get` and keeps
`set` there, and the error goes to `on_error`. Without one, they raise
[`BackendError`][pashe.errors.BackendError]. `add` raises either way: a fallback in one process can't promise one
write across processes.

Think of a one-time code: "there's no code" and "we couldn't read the code" have to look different
to your code, so give such a cache no fallback.
