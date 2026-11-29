# Creating a cache

You met a cache in [Getting started](../../getting-started.md). Let's see everything it takes.
Every option has a default, so you only pass the ones you need.

=== "Sync"

    ```python
    --8<-- "setup/cache_options_sync.py:show"
    ```

=== "Async"

    ```python
    --8<-- "setup/cache_options_async.py:show"
    ```

`Cache` is for `def` functions, and `AsyncCache` for `async def` ones. Their options are the
same.

## The backend

The first argument, and the only one you must pass: where the entries live. A process of its own
can keep them in memory. A service of many processes keeps them in Redis, so every process sees
the others' results. [Choosing a backend](backends/index.md) helps you pick one.

## Prefix

[`prefix`][pashe.Cache(prefix)] goes before every key the cache writes. Give each service its own,
such as `"shop:"`, and several services can share one Redis without their keys meeting.

## Codec and compressor

A result goes to the backend as bytes. The [`codec`][pashe.Cache(codec)] turns it into bytes and
back, and the [`compressor`][pashe.Cache(compressor)] shrinks the bytes. The defaults are JSON
and no compression. See [Codecs](codecs.md) and [Compressors](compressors.md).

## Hooks

[`hooks`][pashe.Cache(hooks)] hear how each call was answered, and each error the cache worked
around. Without one, nobody sees a backend that's down: give at least a `LoggingHook`. See
[Observability](../observability/hooks.md).

## Fallback

[`fallback`][pashe.Cache(fallback)] is where the cache keeps what it loads while its backend
fails, so your source gets one load per key and process instead of one per call. See
[Fallback and breaker](fallback.md).

## The secret of keys

[`key_secret`][pashe.Cache(key_secret)] signs the `{email:hmac}` parts of keys and tags, so an
email never shows up in Redis as it is. You need it only if a template uses `hmac`. See
[Keys](../caching/keys.md).

## Clock

[`clock`][pashe.Cache(clock)] gives the seconds of the Unix time. You pass one only in tests, to
move time forward without waiting: see [Testing](../testing.md).

## Closing it

Close the cache when your application stops: it closes its backend and its fallback. In a
script, use a `with` block. In an application, close it in its lifespan, as
[Getting started](../../getting-started.md#a-cache) shows.

## Recap

- `Cache(backend)` is all you need to start; the rest has defaults.
- Give each service a `prefix`, and give every cache a `LoggingHook` or a hook of yours.
- Next, pick where the entries live: [Choosing a backend](backends/index.md).
