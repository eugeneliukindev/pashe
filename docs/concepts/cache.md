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

- [`backend`][pashe.Cache(backend)]: where the entries live. See [Backends](backends.md).
- [`prefix`][pashe.Cache(prefix)]: goes before every key. See [Several services](#several-services).
- [`codec`][pashe.Cache(codec)]: turns a result into bytes and back. See [Codecs](codecs.md).
- [`hooks`][pashe.Cache(hooks)]: hear of calls and errors. See [Watching it](#watching-it).
- [`fallback`][pashe.Cache(fallback)]: keeps results while the backend fails. See [Fallback](fallback.md).
- [`compressor`][pashe.Cache(compressor)]: shrinks the bytes. See [Compressors](compressors.md).
- [`key_secret`][pashe.Cache(key_secret)]: signs private parts of keys. See [Private data](#private-data).
- [`clock`][pashe.Cache(clock)]: the time, for tests. See [Testing](testing.md).

## Methods

- [`@cache(...)`][pashe.Cache.__call__]: caches a function. See [Cached function](functions.md).
- [`@cache.batch(...)`][pashe.Cache.batch]: caches a function of many items. See [batch](batches.md).
- [`values()`][pashe.Cache.values]: keeps data under keys of yours. See [values](values.md).
- [`@cache.invalidates(...)`][pashe.Cache.invalidates]: drops results after a write. See
  [invalidates](invalidation.md#after-a-write).
- [`invalidate_tags()`][pashe.Cache.invalidate_tags]: drops what a tag names. See [tags](invalidation.md#tags).
- [`invalidate_all()`][pashe.Cache.invalidate_all]: drops every result. See
  [invalidate_all](invalidation.md#everything).
- [`delete_all()`][pashe.Cache.delete_all]: removes the entries. See [delete_all](invalidation.md#removing-entries).
- [`fill()`][pashe.Cache.fill]: the key of a call. See [key](keys.md#fill).
- [`ping()`][pashe.Cache.ping]: whether the backend answers.
- [`close()`][pashe.Cache.close]: closes the backend. See [Closing](#closing).

## Several services

Give each service a `prefix` of its own, such as `"shop:"`, and several can share one Redis without their keys
meeting.

## Watching it

Without a hook, nobody sees a backend that's down: the calls are answered all the same. Give a cache at least a
`LoggingHook`: see [Hooks](hooks.md).

## When the backend fails

A cached function runs instead, so a call never fails because of the cache. With a `fallback` your source gets one
load per key and process meanwhile, instead of one per call: see [Fallback](fallback.md).

## Private data

`key_secret` signs the `{email:hmac}` parts of keys and tags, so an email never shows up in Redis as it is. You need
it only if a template uses `hmac`: see [Digests](keys.md#digests).

## Closing

Close the cache when your application stops: it closes its backend and its fallback. In a script, use a `with` block.
In an application, close it in its lifespan, as [Getting started](../getting-started.md#close-it) shows.
