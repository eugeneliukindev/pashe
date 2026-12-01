# CDN

```python
from pashe.asgi import Sharing, TagHeader
from pashe.contrib.cdn import HttpRequest, HttpResponse, PurgeError
from pashe.contrib.cdn.cloudflare import CloudflareZone
from pashe.contrib.cdn.fastly import FastlyService
```

[`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] tells a CDN what to keep, and the adapters purge it.

## Basic usage

A CDN keeps a response close to your users, so most requests never reach your service. But it
keeps the response for its TTL, even after the data changed. Let's make the CDN keep it, and
purge it by the same tags the cache invalidates.

```python hl_lines="4 11 14"
--8<-- "web/cdn_fastapi.py"
```

A response then looks like this:

```console
cache-control: no-cache
cdn-cache-control: max-age=59, stale-while-revalidate=30
cache-tag: product:1,products
cache-status: pashe; hit; ttl=59
```

The CDN keeps it for its TTL, and answers stale while it fetches a new one, as
`Stale(while_revalidate=30)` says. The client gets `no-cache` and asks the CDN each time, so a
purge reaches it at once.

## `sharing`

Give [`sharing`][pashe.asgi.CacheHeadersMiddleware(sharing)] the header your CDN reads: `Sharing.CDN` for Cloudflare
and Akamai, `Sharing.SURROGATE` for Fastly and Varnish. `Sharing.PUBLIC` lets browsers keep a response too, where no
purge reaches it.

## `tag_header`

[`tag_header`][pashe.asgi.CacheHeadersMiddleware(tag_header)] names the header your CDN purges by, a
[`TagHeader`][pashe.asgi.TagHeader].

The tags are those of the cached calls, as `invalidate_tags` takes them.

!!! warning "A tag the header can't name"

    A tag with a space or a comma, or tags past 16 KB, can't go in the header. Then the response
    is kept by no shared cache: a CDN could never purge it.

## `CloudflareZone` and `FastlyService`

The cache and the CDN are two places that keep old data. `invalidate_tags` reaches the cache alone,
so purge the same tags from the CDN after it. pashe has adapters for Cloudflare and
Fastly; they make the requests, and your HTTP client sends them:

=== "CloudflareZone"

    [`CloudflareZone`][pashe.contrib.cdn.cloudflare.CloudflareZone] purges a zone. The `token` needs the permission
    Cache Purge, and `key_secret` is the one of the cache when the tags have `{name:hmac}`.

    [`AsyncCloudflareZone`][pashe.contrib.cdn.cloudflare.AsyncCloudflareZone] takes an `async def` of `send`.

    === "Sync"

        ```python hl_lines="30 38 39 49"
        --8<-- "web/cdn_purge_sync.py"
        ```

    === "Async"

        ```python hl_lines="32 40 41 51"
        --8<-- "web/cdn_purge_async.py"
        ```

=== "FastlyService"

    [`FastlyService`][pashe.contrib.cdn.fastly.FastlyService] purges a service of Fastly. Its `service_id`
    takes the place of the
    `zone_id`.

    === "Sync"

        ```python hl_lines="30 38 49"
        --8<-- "web/cdn_purge_fastly_sync.py"
        ```

    === "Async"

        ```python hl_lines="32 40 51"
        --8<-- "web/cdn_purge_fastly_async.py"
        ```

- `send`, a [`Send`][pashe.contrib.cdn.Send], is yours: it sends a request with any client, and turns the
  client's errors into
  [`PurgeError`][pashe.contrib.cdn.PurgeError]. Give the client a timeout.
- [`@zone.purges`][pashe.contrib.cdn.cloudflare.CloudflareZone] purges the tags after every call of
  a function that writes. Put it above `@cache.invalidates`: the cache has to drop the tags first,
  or the CDN fetches the old response from it and keeps that.
- `zone.purge_tags(...)` purges them by hand. Not every invalidation needs it: only tags of the
  responses the CDN keeps.

## `PurgeError`

When the CDN refuses or doesn't answer, the call raises `PurgeError`, after the write is done.
The CDN keeps the old response until its TTL ends, so retry the purge: doing it twice does no
harm.

## Transactions

When the write runs in a transaction, purge after the commit, as you
[invalidate after it](../concepts/cache/tags.md#transactions).
