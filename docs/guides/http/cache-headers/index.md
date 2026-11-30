# CacheHeadersMiddleware

[`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] adds caching headers to every
successful `GET` response. Use the one from `pashe.wsgi` for a sync app and the one from
`pashe.asgi` for an async one.

!!! abstract "API Reference"

    [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] -
    [`CacheHeadersHook`][pashe.asgi.CacheHeadersHook] -
    [`Sharing`][pashe.asgi.Sharing]

It adds:

- an `ETag` of the body, so the client can get a `304`;
- when the endpoint made cached calls, `Cache-Control` from their shortest TTL, and
  `Cache-Status` as RFC 9211 describes.

=== "Sync"

    ```python hl_lines="8-9 23"
    --8<-- "web/wsgi_sync.py"
    ```

=== "Async"

    ```python hl_lines="7-8 10"
    --8<-- "web/headers_fastapi.py"
    ```

## Responses

Here's how the FastAPI service from the Async tab answers: one endpoint with one cached function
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

```text title="Who is asked"
200   MISS   client ---> endpoint ---> cache ---> database    the body
200   HIT    client ---> endpoint ---> cache                  the body
304   HIT    client ---> endpoint ---> cache                  no body
```
