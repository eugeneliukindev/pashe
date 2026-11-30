# FastAPI

[`rate_limit`][pashe.contrib.fastapi.rate_limit] from `pashe.contrib.fastapi`, in the `fastapi`
extra, is a dependency. It counts a route's requests with an
[`AsyncRateLimiter`][pashe.AsyncRateLimiter] from `pashe`. [RateLimiter](../../ratelimit/index.md) tells
which limits there are.

!!! abstract "API Reference"

    [`rate_limit`][pashe.contrib.fastapi.rate_limit] -
    [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] -
    [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware]

## `rate_limit`

```python hl_lines="12 30 32 34 37-38 41"
--8<-- "web/fastapi_async.py"
```

!!! warning "`key` is required"

    Behind a proxy, the connection's address is the proxy's address. Make
    [`key`][pashe.contrib.fastapi.rate_limit(key)] read the client from a header your proxy sets.

### Counting

`rate_limit` counts every request to the route. It tells the client what's left in
`RateLimit-Limit`, `RateLimit-Remaining` and `RateLimit-Reset`. Over the limit, it raises
[`RateLimitedError`][pashe.errors.RateLimitedError]. Answer it with your own handler, in the
error format your API already uses. Above, it's a `429` with `Retry-After`.

## Responses

A request within the limit shows how much is left:

```console hl_lines="5 6 7"
$ curl -i 'http://localhost:8000/search?query=kettle' -H 'X-Forwarded-For: 203.0.113.7'
HTTP/1.1 200 OK
content-length: 10
content-type: application/json
ratelimit-limit: 100
ratelimit-remaining: 99
ratelimit-reset: 18

[{"id":1}]
```

The 101st request within the minute is refused by the `RateLimitedError` handler above:

```console hl_lines="2 3"
$ curl -i 'http://localhost:8000/search?query=kettle' -H 'X-Forwarded-For: 203.0.113.7'
HTTP/1.1 429 Too Many Requests
retry-after: 19
content-length: 46
content-type: application/json

{"detail":"rate limited, retry after 18.351s"}
```

## Headers

[`CacheHeadersMiddleware`](../../http/cache-headers/index.md) goes on the application:

```python
--8<-- "web/headers_fastapi.py"
```

To cache an endpoint itself, put `@cache` under its route: see [Cached endpoints](../../http/endpoint.md).

## Application limit

[`RateLimitMiddleware`](../../http/rate-limit.md) limits every request:

```python
--8<-- "web/rate_limit_fastapi.py"
```

## Route limit

`rate_limit` limits a route alone:

```python
--8<-- "web/rate_limit_route_fastapi.py"
```
