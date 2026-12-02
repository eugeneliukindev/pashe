# Serve cached pages

An endpoint answers from the cache, and browsers should know how long the page is fresh.

## Headers and a quota

=== "Sync"

    ```python hl_lines="41 52 67"
    --8<-- "shop/web_sync.py"
    ```

=== "Async"

    ```python hl_lines="43 54 69"
    --8<-- "shop/web_async.py"
    ```

## What a client gets

Send a second request with the first one's `ETag` in `If-None-Match`, and you get `304`, with no
body:

```console title="Two requests to the service" hl_lines="5 6 7 11"
$ curl -i http://localhost:8000/products/1
HTTP/1.1 200 OK
content-length: 56
content-type: application/json
etag: "df1bfd6f846dd0e79ae2c8d6dd82ec32"
cache-control: private, max-age=299
cache-status: pashe; hit; ttl=299

{"id":1,"name":"Kettle","category":"kitchen","price":40}
$ curl -i http://localhost:8000/products/1 -H 'If-None-Match: "df1bfd6f846dd0e79ae2c8d6dd82ec32"'
HTTP/1.1 304 Not Modified
etag: "df1bfd6f846dd0e79ae2c8d6dd82ec32"
cache-control: private, max-age=299
cache-status: pashe; hit; ttl=299
```

See [CacheHeadersMiddleware](../integrations/http-caching/cache-headers.md).
