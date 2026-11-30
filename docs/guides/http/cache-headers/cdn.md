# CDN

A CDN keeps a response close to your users, so most requests never reach your service. But it
keeps the response for its TTL, even after the data changed. Let's make the CDN keep it, and
purge it by the same tags the cache invalidates.

```python hl_lines="4 11 14"
--8<-- "web/cdn_fastapi.py"
```

## Response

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

| [`sharing`][pashe.asgi.CacheHeadersMiddleware(sharing)] | Who keeps a response, and by which header |
| --- | --- |
| `Sharing.PRIVATE`, the default | the client alone: `Cache-Control: private` |
| `Sharing.PUBLIC` | the client and every shared cache: `Cache-Control: public` |
| `Sharing.CDN` | a CDN, by `CDN-Cache-Control` of RFC 9213: Cloudflare, Akamai |
| `Sharing.SURROGATE` | a CDN, by `Surrogate-Control`: Fastly, Varnish |

## `tag_header`

| [`tag_header`][pashe.asgi.CacheHeadersMiddleware(tag_header)] | Header | Tags apart by |
| --- | --- | --- |
| `TagHeader.SURROGATE_KEY` | `Surrogate-Key`, of Fastly | spaces |
| `TagHeader.CACHE_TAG` | `Cache-Tag`, of Cloudflare | commas |
| `TagHeader.EDGE_CACHE_TAG` | `Edge-Cache-Tag`, of Akamai | commas |
| `TagHeader.XKEY` | `xkey`, of the Varnish module | spaces |

The tags are those of the cached calls, as `invalidate_tags` takes them.

!!! warning "A tag the header can't name"

    A tag with a space or a comma, or tags past 16 KB, can't go in the header. Then the response
    is kept by no shared cache: a CDN could never purge it.

## `purges` and `purge_tags`

The cache and the CDN are two places that keep old data. `invalidate_tags` reaches the cache alone,
so purge the same tags from the CDN after it. pashe has adapters for Cloudflare and Fastly; they
make the requests, and your HTTP client sends them:

=== "Sync"

    ```python hl_lines="30 38 39 49"
    --8<-- "web/cdn_purge_sync.py"
    ```

=== "Async"

    ```python hl_lines="32 40 41 51"
    --8<-- "web/cdn_purge_async.py"
    ```

- `send` is yours: it sends a request with any client, and turns the client's errors into
  [`PurgeError`][pashe.contrib.cdn.PurgeError]. Give the client a timeout.
- [`@zone.purges`][pashe.contrib.cdn.cloudflare.CloudflareZone] purges the tags after every call of
  a function that writes. Put it above `@cache.invalidates`: the cache has to drop the tags first,
  or the CDN fetches the old response from it and keeps that.
- `zone.purge_tags(...)` purges them by hand. Not every invalidation needs it: only tags of the
  responses the CDN keeps.

### `CloudflareZone`

| Parameter | What it is |
| --- | --- |
| [`send`][pashe.contrib.cdn.cloudflare.CloudflareZone(send)] | your function that sends an [`HttpRequest`][pashe.contrib.cdn.HttpRequest] and returns an [`HttpResponse`][pashe.contrib.cdn.HttpResponse] |
| [`zone_id`][pashe.contrib.cdn.cloudflare.CloudflareZone(zone_id)] | the zone, from its page at Cloudflare |
| [`token`][pashe.contrib.cdn.cloudflare.CloudflareZone(token)] | a token that may purge it |
| [`key_secret`][pashe.contrib.cdn.cloudflare.CloudflareZone(key_secret)] | the secret of `{name:hmac}` in the tags of `purges` |

[`AsyncCloudflareZone`][pashe.contrib.cdn.cloudflare.AsyncCloudflareZone] takes an `async def` of `send`.

### `FastlyService`

With Fastly it's [`FastlyService`][pashe.contrib.cdn.fastly.FastlyService], with a `service_id` in
place of the `zone_id`. The methods are the same.

### `PurgeError`

When the CDN refuses or doesn't answer, the call raises `PurgeError`, after the write is done.
The CDN keeps the old response until its TTL ends, so retry the purge: doing it twice does no
harm.

### Transactions

When the write runs in a transaction, purge after the commit, as you
[invalidate after it](../../cache/invalidation/invalidates.md#transactions).
