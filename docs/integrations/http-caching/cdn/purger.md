# Purger

[`Purger`][pashe.cdn.Purger] purges the copies a CDN keeps, by the tags the cache invalidates. It takes the API of your
CDN, such as [`Cloudflare`](cloudflare.md) or [`Fastly`](fastly.md), and sends its requests with your HTTP client.

!!! note ""

    Needs a [CDN](index.md) that keeps the responses.

## Basic usage

=== "Sync"

    ```python hl_lines="1 7 32 40"
    from pashe.cdn import Purger

    --8<-- "web/cdn_purge_sync.py"
    ```

=== "Async"

    ```python hl_lines="5 32 40 51"
    --8<-- "web/cdn_purge_async.py"
    ```

[`AsyncPurger`][pashe.cdn.AsyncPurger] takes an `async def` of `send`.

## Parameters

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`send`](#send) | required | |
| [`api`](#api) | required | |
| [`hmac_key`](#hmac_key) | none | the tags have `{name:hmac}` |

### `send`

It sends a request with your HTTP client: see [`Send`](index.md#send).

### `api`

[`api`][pashe.cdn.Purger(api)] is your CDN: [`Cloudflare`](cloudflare.md), [`Fastly`](fastly.md), or a
[`PurgeAPI`][pashe.cdn.PurgeAPI] of your own for another one.

### `hmac_key`

[`hmac_key`][pashe.cdn.Purger(hmac_key)] is the one of the cache, when the tags have `{name:hmac}`.

## Methods

### `purges`

[`@purger.purges`][pashe.cdn.Purger.purges] purges the tags after every call of a function that writes. Put it above
`@cache.invalidates`: the cache has to invalidate the tags first, or the CDN fetches the old response from it and
keeps that.

### `purge_tags`

[`purger.purge_tags(...)`][pashe.cdn.Purger.purge_tags] purges them by hand. Not every invalidation needs it: only tags
of the responses the CDN keeps.
