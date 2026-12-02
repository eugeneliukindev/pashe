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

Then decorate a function, and its results are stored there. `Cache` is for `def` functions, and `AsyncCache` for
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
    4. Shrinks a payload of 1 KB or more.
    5. Makes the values unreadable in the backend.
    6. Who hears how calls went, and of the errors worked around.
    7. Where results go while the backend fails.
    8. The secret of {email:hmac} in keys and tags.
    9. Seconds of the Unix time: a fake one in tests.

=== "Async"

    ```python
    --8<-- "setup/cache_options_async.py"
    ```

    1. Where the entries live: a RedisBackend in production.
    2. Goes before every key, so services can share one Redis.
    3. How a result becomes bytes and back.
    4. Shrinks a payload of 1 KB or more.
    5. Makes the values unreadable in the backend.
    6. Who hears how calls went, and of the errors worked around.
    7. Where results go while the backend fails.
    8. The secret of {email:hmac} in keys and tags.
    9. Seconds of the Unix time: a fake one in tests.

## Parameters

### `backend`

Where the entries live: see [Backends](../backends/index.md).

### `prefix`

Give each service a `prefix` of its own, such as `"shop:"`, and several can share one Redis without their keys
meeting.

### `codec`

It turns a result into bytes and back: see [Codecs](codecs/index.md). A function may have [its own](cached.md#codec).

### `compressor`

It shrinks the bytes: see [Compressors](compressors/index.md). A function may have [its own](cached.md#compressor).

### `cipher`

It makes the bytes unreadable: see [Ciphers](ciphers/index.md). A function may have [its own](cached.md#cipher).

### `hooks`

Without a hook, nobody sees a backend that's down: the calls are answered all the same. Give a cache at least a
`LoggingHook`: see [Hooks](../hooks/index.md).

### `fallback`

It keeps results while the backend fails: see [Fallback](fallback.md).

### `key_secret`

It signs the `{email:hmac}` parts of keys and tags, so an email never shows up in Redis as it is. You need it only if
a template uses `hmac`: see [digests](key.md#digests).

### `clock`

It tells the time. A test gives a clock of its own: see [Testing](../testing.md#clock).

## Methods

### `@cache`

It caches a function: see [@cache](cached.md).

### `@cache.batch`

It caches a function of many items: see [@cache.batch](batch.md).

### `values`

It stores data under keys of yours: see [values](values.md).

### `invalidate_tags`

It drops what a tag names: see [`invalidate_tags`](tags.md#invalidate_tags).

### `@cache.invalidates`

It drops results after a write: see [`@cache.invalidates`](tags.md#invalidates).

### `invalidate_all`

It drops every result: see [`invalidate_all`](tags.md#invalidate_all).

### `delete_all`

It removes the entries: see [`delete_all`](tags.md#delete_all).

### `fill`

The key of a call: see [`fill`](key.md#fill).

### `ping`

[`ping`][pashe.Cache.ping] returns when the backend answers, and raises `BackendError` when it doesn't. Call it in the
readiness check of your service: while Redis is down your functions still work, so decide whether that is ready.

### `open`

[`open`][pashe.Cache.open] starts what the backend runs in the background, such as the subscription of a
[near cache](../backends/near-cache-backend/index.md), and waits for it. A `with` block calls it. Without it the backend
starts on its first call. Call it in each worker, after the fork: see
[Getting started](../../getting-started.md#open-and-close-it).

### `close`

Close the cache when your application stops: it closes its backend and its fallback. In a script, use a `with` block.
In an application, close it in its lifespan, as [Getting started](../../getting-started.md#open-and-close-it) shows.

## When the backend fails

A cached function runs instead, so a call never fails because of the cache. With a `fallback` your source gets one
load per key and process meanwhile, instead of one per call: see [Fallback](fallback.md).
