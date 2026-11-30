# Cache-Control

When the endpoint sets no `Cache-Control`, the middleware picks one like this.

!!! abstract "API Reference"

    [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware]

| The cached calls of the request | What it adds |
| --- | --- |
| none | `ETag` alone |
| every result is fresh for a second or more | `Cache-Control: private, max-age=` the shortest TTL |
| one is stale, or isn't stored | `Cache-Control: private, no-cache` |

## `hook`

How does the middleware know about a request's cached calls? Through a
[`CacheHeadersHook`][pashe.asgi.CacheHeadersHook] from `pashe.asgi`, or
`pashe.wsgi`. Give it to every cache your app calls, and to the middleware as
[`hook`][pashe.asgi.CacheHeadersMiddleware(hook)]. Your endpoint code doesn't change.

Calls to a cache without the hook are left out of `Cache-Control` and `Cache-Status`. `ETag` and
`304` work either way. The ETag is a hash of the response, not of a cached value, so it's correct
whatever else the response holds.

## `sharing`

The default [`sharing`][pashe.asgi.CacheHeadersMiddleware(sharing)], `Sharing.PRIVATE`,
lets only the client keep a response, since cached data may belong to one user. Set
`sharing=Sharing.PUBLIC` only when responses are the same for everyone. Then shared caches
and proxies keep them too.

## Stale windows

A result with [`Stale`](../../options/stale/index.md) windows tells them too, as RFC 5861 names them. A function
with `stale=Stale(while_revalidate=30, if_error=IfError(stale_for=600))` gets
`cache-control: private, max-age=59, stale-while-revalidate=30, stale-if-error=600`. A response of
several results takes the shortest window of each kind, and a window under a second is left out.

## CDN

Behind a CDN, the headers can keep the freshness for the CDN alone, and name tags for its purge:
see [CDN](cdn/index.md).
