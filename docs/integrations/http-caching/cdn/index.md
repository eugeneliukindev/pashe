# CDN

```python
from pashe.web import Sharing, TagHeader
from pashe.cdn import HTTPRequest, HTTPResponse, Purger
from pashe.errors import PurgeError
```

A CDN keeps a response close to your users, so most requests never reach your service. But it keeps the response for
its TTL, even after the data changed. [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] tells a CDN what
to keep, and a [`Purger`](purger.md) purges it.

## Basic usage

Make the CDN keep the response, and purge it by the same tags the cache invalidates:

```python hl_lines="7-11 34 36 39"
--8<-- "web/cdn_fastapi.py"
```

## How it works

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

## Headers for the CDN

Two parameters of `CacheHeadersMiddleware` turn its headers to a CDN:
[`sharing`](../cache-headers.md#share-a-response-with-proxies) gives the header your CDN reads, and
[`tag_header`](../cache-headers.md#tag-responses-for-a-cdn) names the tags it purges by.

## Purge

The cache and the CDN are two places that keep old data. `invalidate_tags` reaches the cache alone, so purge the same
tags from the CDN after it. A [`Purger`](purger.md) does: the API of your CDN makes the requests, and your HTTP client
sends them.

- Cloudflare: give it [`Cloudflare`](cloudflare.md).
- Fastly: give it [`Fastly`](fastly.md).
- Another CDN: give it a [`PurgeAPI`][pashe.cdn.PurgeAPI] of your own.

## Send with your client

[`Send`][pashe.cdn.Send] is yours: it sends a request with any client, and turns the client's errors into
[`PurgeError`][pashe.errors.PurgeError]. It gets an [`HTTPRequest`][pashe.cdn.HTTPRequest] and gives an
[`HTTPResponse`][pashe.cdn.HTTPResponse].

!!! warning "Give the client a timeout"

    Without one, a CDN that doesn't answer holds your write.

## When a purge fails

When the CDN refuses or doesn't answer, the call raises `PurgeError`, after the write is done. When the write itself
raised, its error reaches you, with the failed purge in its notes.

!!! tip "Retry the purge"

    The CDN keeps the old response until its TTL ends. Doing a purge twice does no harm.

## Transactions

When the write runs in a transaction, purge after the commit, as you
[invalidate after it](../../../concepts/cache/tags.md#transactions).
