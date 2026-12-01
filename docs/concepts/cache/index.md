# Cache

[`Cache`][pashe.Cache] joins a backend with the options its functions share.

## Basic usage

A cache needs a backend, the place where results live:

=== "Sync"

    ```python
    from pashe import Cache
    from pashe.backends import MemoryBackend

    cache = Cache(MemoryBackend())  # this process alone
    ```

=== "Async"

    ```python
    from pashe import AsyncCache
    from pashe.backends import AsyncMemoryBackend

    cache = AsyncCache(AsyncMemoryBackend())  # this process alone
    ```

Then decorate a function, and its results are kept there. `Cache` is for `def` functions, and `AsyncCache` for
`async def` ones:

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

Every other option has a default, so you only pass the ones you need. Here they all are:

=== "Sync"

    ```python
    --8<-- "setup/cache_options_sync.py"
    ```

    1. Where the entries live: a RedisBackend in production.
    2. Goes before every key, so services can share one Redis.
    3. How a result becomes bytes and back.
    4. Who hears how calls went, and of the errors worked around.
    5. Where results go while the backend fails.
    6. Shrinks a payload of 1 KB or more.
    7. The secret of {email:hmac} in keys and tags.
    8. Seconds of the Unix time: a fake one in tests.

=== "Async"

    ```python
    --8<-- "setup/cache_options_async.py"
    ```

    1. Where the entries live: a RedisBackend in production.
    2. Goes before every key, so services can share one Redis.
    3. How a result becomes bytes and back.
    4. Who hears how calls went, and of the errors worked around.
    5. Where results go while the backend fails.
    6. Shrinks a payload of 1 KB or more.
    7. The secret of {email:hmac} in keys and tags.
    8. Seconds of the Unix time: a fake one in tests.

## Parameters

| Name | What it is |
| --- | --- |
| [`backend`](../backends/index.md) | where the entries live |
| [`prefix`](#prefix) | goes before every key |
| [`codec`](codecs/index.md) | turns a result into bytes and back |
| [`hooks`](#hooks) | hear of calls and errors |
| [`fallback`](fallback.md) | keeps results while the backend fails |
| [`compressor`](compressors/index.md) | shrinks the bytes |
| [`key_secret`](#key_secret) | signs private parts of keys |
| `clock` | the time, for tests: see [Testing](../testing.md#clock) |

## Methods

| Name | What it is |
| --- | --- |
| [`@cache(...)`](cached.md) | caches a function |
| [`@cache.batch(...)`](batch.md) | caches a function of many items |
| [`values`](values.md) | keeps data under keys of yours |
| [`invalidate_tags`](tags.md#invalidate_tags) | drops what a tag names |
| [`@cache.invalidates(...)`](tags.md#invalidates) | drops results after a write |
| [`invalidate_all`](tags.md#invalidate_all) | drops every result |
| [`delete_all`](tags.md#delete_all) | removes the entries |
| [`fill`](key.md#fill) | the key of a call |
| [`ping`](#ping) | whether the backend answers |
| [`close`](#close) | closes the backend and the fallback |

## `prefix`

Give each service a `prefix` of its own, such as `"shop:"`, and several can share one Redis without their keys
meeting.

## `hooks`

Without a hook, nobody sees a backend that's down: the calls are answered all the same. Give a cache at least a
`LoggingHook`: see [Hooks](../hooks/index.md).

## `key_secret`

It signs the `{email:hmac}` parts of keys and tags, so an email never shows up in Redis as it is. You need it only if
a template uses `hmac`: see [digests](key.md#digests).

## `ping`

[`ping`][pashe.Cache.ping] returns when the backend answers, and raises `BackendError` when it doesn't. Call it in the
readiness check of your service: while Redis is down your functions still work, so decide whether that is ready.

## `close`

Close the cache when your application stops: it closes its backend and its fallback. In a script, use a `with` block.
In an application, close it in its lifespan, as [Getting started](../../getting-started.md#close-it) shows.

## When the backend fails

A cached function runs instead, so a call never fails because of the cache. With a `fallback` your source gets one
load per key and process meanwhile, instead of one per call: see [Fallback](fallback.md).
