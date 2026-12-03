# CacheHeadersMiddleware

=== "ASGI"

    ```python
    from pashe.asgi import CacheHeadersMiddleware
    ```

=== "WSGI"

    ```python
    from pashe.wsgi import CacheHeadersMiddleware
    ```

A client keeps a response only as long as its headers say, and an endpoint doesn't know the TTLs of the cached calls
behind it. [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] adds caching headers to every successful
`GET` response. Use the one from `pashe.wsgi` for a sync app and the one from `pashe.asgi` for an async one.

## Basic usage

Add it to the application:

=== "ASGI"

    ```python hl_lines="8 34"
    --8<-- "web/headers_fastapi.py"
    ```

=== "WSGI"

    ```python hl_lines="8 32"
    --8<-- "web/headers_flask.py"
    ```

## How it works

It adds:

- an `ETag` of the body, so the client can get a `304`;
- when the endpoint made cached calls, `Cache-Control` from their shortest TTL, and
  `Cache-Status` as RFC 9211 describes.

## Any application

A middleware wraps the application, so it works in a framework that has no page here, of either protocol:

=== "ASGI"

    ```python hl_lines="4 21"
    --8<-- "web/asgi_any.py"
    ```

=== "WSGI"

    ```python hl_lines="9 46"
    --8<-- "web/wsgi_sync.py"
    ```

[FastAPI](../frameworks/fastapi.md), [Starlette](../frameworks/starlette.md), [Litestar](../frameworks/litestar.md), [Flask](../frameworks/flask.md) and
[Django](../frameworks/django.md) show where each framework puts it.

## Responses

Here's how that service answers: one endpoint with one cached function
behind it. The first request runs `get_product`. It's a miss, fresh for its 60-second TTL, minus
the time the request took.

```console hl_lines="5 6 7"
$ curl -i http://localhost:8000/products/1
HTTP/1.1 200 OK
content-length: 24
content-type: application/json
etag: "a761cd8c95a5db71c678ea1e5c290d8a"
cache-control: private, max-age=59
cache-status: pashe; fwd=miss; ttl=59

{"id":1,"name":"Kettle"}
```

The next one is answered from the cache. Same body, so same `ETag`.

```console hl_lines="7"
$ curl -i http://localhost:8000/products/1
HTTP/1.1 200 OK
content-length: 24
content-type: application/json
etag: "a761cd8c95a5db71c678ea1e5c290d8a"
cache-control: private, max-age=59
cache-status: pashe; hit; ttl=59

{"id":1,"name":"Kettle"}
```

A client that kept the response sends its `ETag`, and gets a `304` without the body.

```console hl_lines="2"
$ curl -i http://localhost:8000/products/1 -H 'If-None-Match: "a761cd8c95a5db71c678ea1e5c290d8a"'
HTTP/1.1 304 Not Modified
etag: "a761cd8c95a5db71c678ea1e5c290d8a"
cache-control: private, max-age=59
cache-status: pashe; hit; ttl=59
```

The ASGI server adds its own headers, such as `date` and `server`. They're left out here.

### 304 responses

The ETag is a hash of the body, so the endpoint has to run to compute it. A `304` only saves
the transfer. A streamed response passes through as it is, and so does a WSGI response without
`Content-Length`.

### Which calls count

The middleware records every cached call of the request, of every cache, with
[`pashe.recorded_calls()`][pashe.recorded_calls], and sets `Cache-Control` and `Cache-Status` from them. Your caches
and your endpoint code don't change. `ETag` and `304` don't depend on them: the ETag is a hash of the response, not of a
cached value, so it's correct whatever else the response holds.

## Parameters

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`sharing`](#sharing) | `Sharing.PRIVATE`: the client alone keeps a response | the responses are the same for everyone, or a CDN keeps them |
| [`tag_header`](#tag_header) | none | a CDN purges the responses by tag |
| [`vary`](#vary) | none | your responses differ by a request header, such as `Accept-Language` |
| [`bypass_when`](#bypass_when) | no request skips the stored results | staff must see fresh data on a hard refresh |

### `sharing`

The default [`sharing`][pashe.asgi.CacheHeadersMiddleware(sharing)], `Sharing.PRIVATE`,
lets only the client keep a response, since cached data may belong to one user. Set
`sharing=Sharing.PUBLIC` only when responses are the same for everyone. Then shared caches
and proxies keep them too. Behind a CDN, give the header your CDN reads: `Sharing.CDN` for Cloudflare and Akamai,
`Sharing.SURROGATE` for Fastly and Varnish; browsers then ask the CDN each time, so a purge reaches them at once.

### `tag_header`

[`tag_header`][pashe.asgi.CacheHeadersMiddleware(tag_header)] names the header your CDN purges by, a
[`TagHeader`][pashe.web.TagHeader]. The tags are those of the cached calls, as `invalidate_tags` takes them: see
[CDN](cdn/index.md).

!!! warning "A tag the header can't name"

    A tag your CDN can't purge, such as one with a space, a comma or a letter past ASCII, or tags past 16 KB, can't go
    in the header. Then the response is kept by no shared cache: a CDN could never purge it.

### `vary`

[`vary`][pashe.asgi.CacheHeadersMiddleware(vary)] names the request headers your responses differ by, such as
`["Accept-Language"]`, in `Vary`. A shared cache then keeps one copy for each language, not one for all. The middleware
adds them after what your application named.

!!! warning "A response of one user"

    A request with `Authorization`, or a response that sets a cookie, belongs to one user. Whatever `sharing` says, the
    response is `private`, and no shared cache keeps it.

### `bypass_when`

A browser on a hard refresh, or `curl -H 'Cache-Control: no-cache'`, asks to skip every stored
response. So does HTTP/1.0's `Pragma: no-cache`.

#### Allowing

The middleware lets such a request through to the source only if
[`bypass_when`][pashe.asgi.CacheHeadersMiddleware(bypass_when)] allows it. Then its cached
calls load, store what they loaded for the next requests, and answer with
`Cache-Status: pashe; fwd=request`. Any other request with the header is answered from the cache,
as if the header weren't there.

```python hl_lines="10 42"
--8<-- "web/no_cache_fastapi.py"
```

```console hl_lines="2 4"
$ curl -si http://localhost:8000/products/1 -H 'Cache-Control: no-cache' | grep cache-status
cache-status: pashe; hit; ttl=59
$ curl -si http://localhost:8000/products/1 -H 'Cache-Control: no-cache' -H 'X-Role: staff' | grep cache-status
cache-status: pashe; fwd=request; ttl=60
```

#### `no_cache`

`Cache-Control: max-age=0`, which a browser sends on a plain refresh, doesn't count. In code,
`with` [`pashe.no_cache()`][pashe.no_cache] does the same for every cached call in the block.

!!! warning "Any client can send the header"

    Every allowed request loads from the source, so an allowed client could skip the cache
    whenever it wants. By default no one is allowed. Allow only those you trust, such as staff
    behind your login.

## `Cache-Control`

When the endpoint sets no `Cache-Control`, the middleware picks one like this.

| The cached calls of the request | What it adds |
| --- | --- |
| none | `ETag` alone |
| every result is fresh for a second or more | `Cache-Control: private, max-age=` the shortest TTL |
| one is stale, or isn't stored | `Cache-Control: private, no-cache` |

### Stale windows

A result with [`Stale`](../../concepts/cache/options/stale.md) stale windows tells them too, as RFC 5861 names them. A function
with `stale=Stale(while_revalidate=30, if_error=600)` gets
`cache-control: private, max-age=59, stale-while-revalidate=30, stale-if-error=600`. A response of
several results takes the shortest stale window of each kind, and one under a second is left out.

### CDN

Behind a CDN, the headers can keep the freshness for the CDN alone, and name tags for its purge:
see [CDN](cdn/index.md).

## Under WSGI

The middleware of `pashe.wsgi` takes the same parameters, for `Cache` and threads. A response without
`Content-Length`, such as a streamed one, passes as it is: the middleware would have to hold its whole body to hash
it.
