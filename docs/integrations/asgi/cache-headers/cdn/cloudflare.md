# CloudflareZone

```python
from pashe.contrib.cdn.cloudflare import CloudflareZone
```

[`CloudflareZone`][pashe.contrib.cdn.cloudflare.CloudflareZone] purges the tags of a zone of Cloudflare.

Needs: a [CDN](index.md) that keeps the responses, with `TagHeader.CACHE_TAG`. No extra.

## Basic usage

=== "Sync"

    ```python hl_lines="30 38 39 49"
    --8<-- "web/cdn_purge_sync.py"
    ```

=== "Async"

    ```python hl_lines="32 40 41 51"
    --8<-- "web/cdn_purge_async.py"
    ```

[`AsyncCloudflareZone`][pashe.contrib.cdn.cloudflare.AsyncCloudflareZone] takes an `async def` of `send`.

## Parameters

| Name | What it is |
| --- | --- |
| [`send`](index.md#send) | sends a request with your HTTP client |
| [`zone_id`][pashe.contrib.cdn.cloudflare.CloudflareZone(zone_id)] | which zone |
| [`token`][pashe.contrib.cdn.cloudflare.CloudflareZone(token)] | an API token with the permission Cache Purge |
| [`key_secret`][pashe.contrib.cdn.cloudflare.CloudflareZone(key_secret)] | the one of the cache, when the tags have `{name:hmac}` |

## Methods

| Name | What it is |
| --- | --- |
| [`@zone.purges(...)`](#purges) | purges after a function that writes |
| [`purge_tags`](#purge_tags) | purges by hand |

## `purges`

[`@zone.purges`][pashe.contrib.cdn.cloudflare.CloudflareZone] purges the tags after every call of
a function that writes. Put it above `@cache.invalidates`: the cache has to drop the tags first,
or the CDN fetches the old response from it and keeps that.

## `purge_tags`

`zone.purge_tags(...)` purges them by hand. Not every invalidation needs it: only tags of the
responses the CDN keeps.
