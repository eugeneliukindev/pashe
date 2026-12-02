# Cache

[`Cache`][pashe.Cache] joins a backend with the options its functions share.

!!! note ""

    What it stores is shared by every process over its backend.

!!! tip "The options of the cache are the defaults of its functions"

    `ttl`, `stale`, `stampede`, `load`, `store`, `not_found`, `codec`, `compressor` and `cipher` given to `Cache(...)`
    are those of every function that gives none. `@cache(...)`, `@cache.batch(...)` and `cache.values(...)` replace
    each one they give, and a group as a whole:

    ```python
    cache = Cache(backend, ttl=300, stale=Stale(while_revalidate=60))  # every function, by default

    @cache(key="user:{user_id}")  # 300 s, and the stale window of the cache
    def get_user(user_id: int) -> User: ...

    @cache(ttl=60, stale=Stale(if_error=IfError(stale_for=600)))  # its own ttl, and its own Stale, whole
    def get_rate(currency: str) -> float: ...
    ```

    [Options](options/index.md#where-each-option-goes) shows where each option goes.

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

    ```python hl_lines="4 12"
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

    ```python hl_lines="4 12"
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

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`backend`](#backend) | required | never: it's where the results live |
| [`prefix`](#prefix) | "" | services share one backend |
| [`ttl`](#ttl) | none | every function should have one TTL |
| [`stale`](#stale) | no window | every function should answer old results |
| [`stampede`](#stampede) | one load per key and process | every function loads under a lock |
| [`load`](#load) | no limit, no timeout | every function should spare the source |
| [`store`](#store) | every result | every function keeps only some results |
| [`not_found`](#not_found) | none | every function keeps "not found" |
| [`codec`](#codec) | `JSONCodec` | your functions return dataclasses or models |
| [`compressor`](#compressor) | none | results are large |
| [`cipher`](#cipher) | none | results are secret |
| [`hooks`](#hooks) | none | always: you need to see what the cache works around |
| [`fallback`](#fallback) | none | the backend may go down |
| [`hmac_key`](#hmac_key) | none | a template uses `{name:hmac}` |
| [`clock`](#clock) | the wall clock | tests |

### `backend`

Where the entries live: see [Backends](../backends/index.md).

### `prefix`

Give each service a `prefix` of its own, such as `"shop:"`, and several can share one Redis without their keys
meeting.

### `ttl`

[`ttl`][pashe.Cache(ttl)] is the TTL of every function and values that give none. Without it, each gives its own.

```python
cache = Cache(backend, ttl=300, stale=Stale(while_revalidate=60))


@cache(key="user:{user_id}")  # 300 s, and 60 s stale while it refreshes
def get_user(user_id: int) -> User: ...


@cache(ttl=60, key="rate:{currency}")  # its own ttl, the stale window of the cache
def get_rate(currency: str) -> float: ...
```

### `stale`

[`stale`][pashe.Cache(stale)] is the [`Stale`](options/stale.md) of every function that gives none.

### `stampede`

[`stampede`][pashe.Cache(stampede)] is the [`Stampede`](options/stampede.md) of every function that gives none.

### `load`

[`load`][pashe.Cache(load)] is the [`Load`](options/load.md) of every function that gives none.

### `store`

[`store`][pashe.Cache(store)] is the [`Store`](options/store.md) of every function that gives none.

### `not_found`

[`not_found`][pashe.Cache(not_found)] is the [`NotFound`](options/not-found.md) of every function that gives none. A batch
takes none.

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

### `hmac_key`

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

### `format`

The key of a call: see [`format`](key.md#format).

### `ping`

[`ping`][pashe.Cache.ping] returns when the backend answers, and raises `BackendError` when it doesn't. Call it in the
readiness check of your service: while Redis is down your functions still work, so decide whether that is ready.

### `open`

[`open`][pashe.Cache.open] starts what the backend runs in the background, such as the subscription of a
[near cache](../backends/near-cache-backend/index.md), and waits for it. A `with` block calls it. Without it the backend
starts on its first call. Call it in each worker, after the fork: see
[First cache](../../getting-started.md#open-and-close-it).

### `close` and `aclose`

Close the cache when your application stops: it closes its backend and its fallback. An `AsyncCache` closes with
`aclose`, as `contextlib.aclosing` names it. In a script, use a `with` block.
In an application, close it in its lifespan, as [First cache](../../getting-started.md#open-and-close-it) shows.

## When the backend fails

A cached function runs instead, so a call never fails because of the cache. With a `fallback` your source gets one
load per key and process meanwhile, instead of one per call: see [Fallback](fallback.md).
