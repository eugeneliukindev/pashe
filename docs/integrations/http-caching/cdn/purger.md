# Purging

[`Purger`][pashe.cdn.Purger] purges the copies a CDN keeps, by the tags the cache invalidates. It takes the API of your
CDN, such as [`Cloudflare`](cloudflare.md) or [`Fastly`](fastly.md), and sends its requests with your HTTP client.

!!! note ""

    Needs a [CDN](index.md) that keeps the responses.

## Basic usage

=== "Sync"

    ```python hl_lines="1 5-8 10 32 40 51"
    from pashe.cdn import Purger

    --8<-- "web/cdn_purge_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-6 8 32 40 51"
    --8<-- "web/cdn_purge_async.py"
    ```

[`send`][pashe.cdn.Purger(send)] sends a request with your HTTP client, as
[Send with your client](index.md#send-with-your-client) tells. [`api`][pashe.cdn.Purger(api)] is your CDN:
[`Cloudflare`](cloudflare.md), [`Fastly`](fastly.md), or a [`PurgeAPI`][pashe.cdn.PurgeAPI] of your own for another one.
[`AsyncPurger`][pashe.cdn.AsyncPurger] takes an `async def` of `send`.

## Purge after a write

[`@purger.purges`][pashe.cdn.Purger.purges] purges the tags after every call of a function that writes.

!!! warning "Put it above `@cache.invalidates`"

    The cache has to invalidate the tags first, or the CDN fetches the old response from it and keeps that.

## Purge by hand

[`purger.purge_tags(...)`][pashe.cdn.Purger.purge_tags] purges them by hand.

!!! tip "Purge only what the CDN keeps"

    Not every invalidation needs a purge: only tags of the responses the CDN keeps.

## Purge tags with an HMAC

[`hmac_key`][pashe.cdn.Purger(hmac_key)] is the one of the cache, when the tags have `{name:hmac}`.
