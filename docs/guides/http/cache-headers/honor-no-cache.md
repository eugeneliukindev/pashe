# honor_no_cache

A browser on a hard refresh, or `curl -H 'Cache-Control: no-cache'`, asks to skip every stored
response. So does HTTP/1.0's `Pragma: no-cache`.

!!! abstract "API Reference"

    [`honor_no_cache`][pashe.asgi.CacheHeadersMiddleware(honor_no_cache)]

## Allowing

The middleware lets such a request through to the source only if
[`honor_no_cache`][pashe.asgi.CacheHeadersMiddleware(honor_no_cache)] allows it. Then its cached
calls load, store what they loaded for the next requests, and answer with
`Cache-Status: pashe; fwd=request`. Any other request with the header is answered from the cache,
as if the header weren't there.

```python hl_lines="15-16 19"
--8<-- "web/no_cache_fastapi.py"
```

```console hl_lines="2 4"
$ curl -si http://localhost:8000/products/1 -H 'Cache-Control: no-cache' | grep cache-status
cache-status: pashe; hit; ttl=59
$ curl -si http://localhost:8000/products/1 -H 'Cache-Control: no-cache' -H 'X-Role: staff' | grep cache-status
cache-status: pashe; fwd=request; ttl=60
```

## `no_cache`

`Cache-Control: max-age=0`, which a browser sends on a plain refresh, doesn't count. In code,
`with` [`pashe.no_cache()`][pashe.no_cache] does the same for every cached call in the block.

!!! warning "Any client can send the header"

    Every allowed request loads from the source, so an allowed client could skip the cache
    whenever it wants. By default no one is allowed. Allow only those you trust, such as staff
    behind your login.
