# The cache

[`Cache`][pashe.Cache] joins a backend with the options its functions share. `Cache` is for `def` functions, and
`AsyncCache` for `async def` ones.

!!! note ""

    What it stores is shared by every process over its backend.

!!! tip "The options of the cache are the defaults of its functions"

    A function that gives an option of its own replaces the cache's, as [Options](options/index.md) shows.

## Basic usage

Give a cache a backend, the place where results live, and decorate a function: its results are stored there.

=== "Sync"

    ```python hl_lines="4 7"
    from pashe import Cache
    from pashe.backends import MemoryBackend

    cache = Cache(MemoryBackend())  # this process alone


    @cache(ttl=300, key="user:{user_id}")
    def get_user(user_id: int) -> dict:
        return fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

=== "Async"

    ```python hl_lines="4 7"
    from pashe import AsyncCache
    from pashe.backends import AsyncMemoryBackend

    cache = AsyncCache(AsyncMemoryBackend())  # this process alone


    @cache(ttl=300, key="user:{user_id}")
    async def get_user(user_id: int) -> dict:
        return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

## How it works

A backend stores bytes, so a result takes three steps to get there, and the same three back:

```mermaid
flowchart LR
    result([your result]) -- codec --> bytes[bytes] -- compressor --> shorter[fewer bytes] -- cipher --> backend[(backend)]
```

1. The [codec](codecs/index.md) turns the result into bytes, and on a read rebuilds the type the function returns.
2. The [compressor](compressors/index.md) shrinks those bytes, and expands them on a read.
3. The [cipher](ciphers/index.md) encrypts them, and decrypts them on a read. Encrypted bytes don't shrink, so it is
   the last.

Each step is an option of the cache: [`codec`](options/index.md#store-a-function-in-its-own-format),
[`compressor`](options/index.md#shrink-the-results-of-one-function) and
[`cipher`](options/index.md#encrypt-the-results-of-one-function), or of one function.

## Make a cache

[`backend`][pashe.Cache(backend)] is where the entries live: see [Backends](../backends/index.md). Every other option
has a default, so you only pass the ones you need. Here they all are:

=== "Sync"

    ```python hl_lines="4-10 12-22"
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

    ```python hl_lines="4-10 12-22"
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

It also takes the options of its functions, such as [`ttl`][pashe.Cache(ttl)] and [`stale`][pashe.Cache(stale)].

## Cache an async function

`Cache` caches `def` functions, and `AsyncCache` `async def` ones: see
[Sync and async](../../concepts.md#sync-and-async).

!!! failure "Don't: decorate an async def with a Cache"

    ```python hl_lines="1-2 4 6-7"
    --8<-- "mistakes/async_under_cache_wrong.py"

    --8<-- "mistakes/async_under_cache_wrong.use"
    ```

    ```text
    TypeError: get_user is async: cache it with AsyncCache
    ```

!!! success "Do: use an AsyncCache"

    ```python hl_lines="1-2 4 7"
    --8<-- "mistakes/async_under_cache_right.py"

    --8<-- "mistakes/async_under_cache_right.use"
    ```

## Share one Redis between services

Give each service a [`prefix`][pashe.Cache(prefix)] of its own, such as `"shop:"`, and several can share one Redis
without their keys meeting.

## Log what the cache does

Give [`hooks`][pashe.Cache(hooks)] at least a `LoggingHook`, as [Hooks](../hooks/index.md) shows.

!!! warning "A cache with no hook hides an outage"

    Calls are answered all the same while the backend is down, so nobody sees it.

## Hide personal data in keys and tags

[`hmac_key`][pashe.Cache(hmac_key)] signs the `{email:hmac}` parts of keys and tags, so an email never shows up in
Redis as it is. You need it only if a template uses `hmac`, as [Digests](key.md#digests) shows.

## Fake the time in tests

[`clock`][pashe.Cache(clock)] tells the time. A test gives a clock of its own, as [Testing](../testing.md#move-the-time-forward) shows.

## Open and close the cache

### Open it where the application starts

[`open`][pashe.Cache.open] connects the backend and the fallback, and starts what they run in the background, such as
the subscription of a [near cache](../backends/near-cache-backend/index.md). Call it where the application starts, in
each worker, as [First cache](../../getting-started.md#open-and-close-it) and
[Workers and fork](../../production/workers.md) show.

### Close it when the application stops

Closing waits for the refreshes in the background, then closes the backend and the fallback.

!!! warning "A closed cache stays closed"

    It refuses every call with [`ClosedError`][pashe.errors.ClosedError], and opens no more: make a new one.

## Check that the backend answers

[`ping`][pashe.Cache.ping] returns when the backend answers, and raises `BackendError` when it doesn't.

!!! tip "Decide what ready means"

    Call `ping` in the readiness check of your service. While Redis is down your functions still work, so a failed ping
    need not mean "not ready".

## When the backend fails

A cached function runs instead, so a call never fails because of the cache. A [`fallback`][pashe.Cache(fallback)] spares
your source meanwhile, as [Fallback](fallback.md) shows.
